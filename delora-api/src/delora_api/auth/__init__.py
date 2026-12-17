"""Accounts, roles, sessions, CSRF, rate limits and the user action audit (I-33).

Server mode only: in local mode (one machine, loopback) there is no sign-in and every request acts
as the local operator with the Admin role.
"""
