
# Database Connection Pool Exhaustion

Source ID: RUNBOOK-001
Document Type: Runbook
Service: Backend Applications
Category: Database

## Overview

Database connection pool exhaustion occurs when an application cannot obtain an available database connection because all connections in its configured pool are currently occupied.

This can cause requests to fail, increase response latency and prevent application components from accessing the database.

## Common Symptoms

- Errors indicating that a database connection cannot be acquired.
- HikariCP reports that active connections are approaching the configured maximum.
- API response times increase significantly.
- Database-dependent requests begin failing.
- Connection acquisition timeouts appear in application logs.

## Diagnostic Steps

1. Inspect the connection pool's active, idle and maximum connection counts.
2. Check whether active connections consistently reach the configured maximum.
3. Review connection acquisition timeout errors.
4. Inspect database query execution times.
5. Check whether application code correctly releases connections after use.
6. Review recent deployments that may have changed database access patterns.

## Recommended Remediation

- Investigate potential connection leaks.
- Ensure database connections are released after operations.
- Identify and optimize long-running queries.
- Review the maximum connection pool size against database capacity.
- Check whether application instances are collectively exceeding database connection limits.

## Escalation

Escalate to the database or platform engineering team if connection exhaustion persists after application-level checks.

Do not increase the connection pool size without first checking the database's maximum connection capacity.
