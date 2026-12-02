
# Historical Incident: Payment Service Connection Pool Exhaustion

Source ID: HIST-001
Document Type: Historical Incident
Service: Payment Service
Category: Database
Severity: High

## Incident Summary

The payment service experienced intermittent request failures because the application exhausted its available database connections.

## Observed Symptoms

- Database connection acquisition timeouts.
- Active database connections consistently reached the configured maximum.
- Increased payment API response latency.
- Failed payment processing requests.

## Root Cause

The application's database connection pool reached its maximum capacity. Several requests held connections longer than expected, preventing other requests from acquiring available connections.

## Resolution

The engineering team:

1. Identified long-running database operations.
2. Investigated connection lifecycle management.
3. Corrected the connection handling issue.
4. Monitored active and idle connection counts after deployment.

## Lessons Learned

- Monitor connection pool utilization.
- Investigate connection acquisition timeouts early.
- Review connection lifecycle management when database-dependent requests begin failing.
- Do not increase connection pool size without checking database capacity.

## Expected Diagnostic Indicators

- High active-to-maximum connection ratio.
- Connection acquisition timeout errors.
- Increased database-dependent API latency.
