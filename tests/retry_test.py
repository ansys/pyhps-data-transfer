# Copyright (C) 2024 - 2026 ANSYS, Inc. and/or its affiliates.
# SPDX-License-Identifier: MIT
#
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""This module contains tests for verifying the retry mechanism in the Data Transfer API
from the Ansys HPS Data Transfer Client.
"""

import logging

import httpx

from ansys.hps.data_transfer.client.api.retry import _lookup_max_time, _lookup_max_tries, retry
from ansys.hps.data_transfer.client.exceptions import HPSError, NotReadyError, TimeoutError, raise_for_status

log = logging.getLogger(__name__)


class Counter:
    """Simple counter class."""

    def __init__(self):
        self.value = 0

    def increment(self):
        self.value += 1
        return self.value


def test_retry_environment_limits(monkeypatch):
    """Verify that each retry limit uses its own numeric environment value."""
    monkeypatch.setenv("ANSYS_DT_CLIENT_RETRY_MAX_TRIES", "3")
    monkeypatch.setenv("ANSYS_DT_CLIENT_RETRY_MAX_TIME", "12.5")

    max_tries = _lookup_max_tries()
    max_time = _lookup_max_time()
    assert isinstance(max_tries, int)
    assert max_tries == 3
    assert isinstance(max_time, float)
    assert max_time == 12.5


def test_retry_environment_defaults(monkeypatch):
    """Verify retry defaults when both environment variables are unset."""
    monkeypatch.delenv("ANSYS_DT_CLIENT_RETRY_MAX_TRIES", raising=False)
    monkeypatch.delenv("ANSYS_DT_CLIENT_RETRY_MAX_TIME", raising=False)

    assert _lookup_max_tries() == 40
    assert _lookup_max_time() == 300


def test_retry_environment_max_tries(monkeypatch):
    """Verify that the decorator enforces the configured attempt limit."""
    monkeypatch.setenv("ANSYS_DT_CLIENT_RETRY_MAX_TRIES", "2")
    monkeypatch.setenv("ANSYS_DT_CLIENT_RETRY_MAX_TIME", "30")
    count = Counter()

    @retry(raise_on_giveup=False, jitter=lambda wait: 0)
    def fail():
        count.increment()
        raise httpx.ConnectError("Connection failed")

    fail()

    assert count.value == 2


def test_retry_not_ready(client, storage_path):
    """Test retrying on NotReadyError."""
    count = Counter()

    @retry(max_time=1, max_tries=2, raise_on_giveup=False)
    def test_func(count):
        count.increment()
        raise NotReadyError("Not ready")

    test_func(count)

    assert count.value > 0


def test_retry_timeout_error(client, storage_path):
    """Test retrying on TimeoutError."""
    count = Counter()

    @retry(max_time=1, max_tries=20, raise_on_giveup=False)
    def test_func(count):
        count.increment()
        raise TimeoutError("Timeout")

    test_func(count)

    # Should give up immediately
    assert count.value == 1


def test_retry_hpserror_giveup(client, storage_path):
    """Test retrying on HPSError with give_up=True."""
    count = Counter()

    @retry(max_time=1, max_tries=20, raise_on_giveup=False)
    def test_func(count):
        count.increment()
        raise HPSError("HPSError", give_up=True)

    test_func(count)

    # Should give up immediately
    assert count.value == 1


def test_give_up_status(client, storage_path):
    """Test give_up_on status codes."""
    count = Counter()

    @retry(max_time=1, max_tries=20, raise_on_giveup=False)
    def test_func(count, code):
        resp = httpx.Response(status_code=code, request=httpx.Request("GET", "http://localhost"))
        raise_for_status(resp)
        count.increment()

    give_up_on = [401, 403]
    codes = give_up_on + [200, 202]
    for code in codes:
        test_func(count, code)

    # Should give up immediately
    assert count.value == len(give_up_on)
