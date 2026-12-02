
# API Request Timeout

Source ID: RUNBOOK-002
Document Type: Runbook
Service: Backend Applications
Category: API Performance

## Overview

An API request timeout occurs when a service takes longer than the permitted time to return a response. This may happen because of slow database queries, overloaded application resources or delays from downstream services.

## Common Symptoms

- Requests return HTTP 504 Gateway Timeout or HTTP 408 Request Timeout.
- API response latency increases.
- Requests remain pending for unusually long periods.
- Application logs contain timeout exceptions.
- Error rates increase when traffic or downstream latency increases.

## Diagnostic Steps

1. Identify the affected API endpoints.
2. Compare average and percentile response times against normal operating levels.
3. Inspect application logs for timeout exceptions.
4. Check database query duration and connection availability.
5. Inspect downstream service response times.
6. Review recent deployments and configuration changes.
7. Check whether CPU, memory or worker capacity is constrained.

## Recommended Remediation

- Optimize slow database queries.
- Investigate and resolve delays in downstream services.
- Review timeout configurations across service boundaries.
- Check application worker and resource capacity.
- Apply appropriate retry policies with bounded attempts and backoff.
- Avoid increasing timeout limits without identifying the underlying cause.

## Escalation

Escalate to the relevant service owner if the timeout originates from a downstream dependency or infrastructure limitation.
