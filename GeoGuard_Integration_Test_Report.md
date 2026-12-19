# GeoGuard — Integration Testing Report

**Course:** CSE327 — Software Engineering  
**Project:** GeoGuard  
**Testing Stage:** Stage 4 — Integration Testing

## 1. Objective

The objective of integration testing is to verify that the Coordinator Agent and specialist agents are available and can establish communication with one another.

## 2. Integration Environment

| Component | Port |
|---|---:|
| Land Use Agent | 8000 |
| Coordinator Agent | 8001 |
| Satellite Data Agent | 8002 |
| Change Detection Agent | 8003 |

## 3. Live Health Check Results

The following health endpoints were checked using PowerShell Invoke-RestMethod.

| Agent | Endpoint | Actual Result |
|---|---|---|
| Land Use Agent | /health | Healthy |
| Coordinator Agent | /health | Healthy |
| Satellite Data Agent | /health | Healthy |
| Change Detection Agent | /health | Healthy |

The Coordinator response confirmed:

`"all_agents_connected": true`

The specialist agents were reported as healthy by the Coordinator.

## 4. Integration Testing Observation

The initial health check found that the Satellite Data Agent was unavailable. After starting the service again, the health checks were repeated successfully.

This demonstrates the importance of checking service availability before integration testing.

## 5. Limitations

- Full request-routing and specialist-response workflows were not completed in this test session.
- Existing automated coordinator integration tests use mocks.
- A successful health check does not prove successful satellite metadata retrieval or model predictions through the complete frontend workflow.

## 6. Conclusion

All four backend agents responded successfully to their health endpoints, and the Coordinator reported that all specialist agents were connected.

The live health-check integration test passed. Further functional integration, performance, stress, and regression testing should be performed to complete the remaining integration testing activities.