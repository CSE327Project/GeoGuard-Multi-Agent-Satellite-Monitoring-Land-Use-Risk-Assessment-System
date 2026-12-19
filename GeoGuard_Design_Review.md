# GeoGuard — System and Software Design Review

**Course:** CSE327 — Software Engineering  
**Project:** GeoGuard — Multi-Agent Geospatial Monitoring System  
**Testing Stage:** Stage 2 — System and Software Design

## 1. Purpose of the Design Review

The purpose of this review is to verify whether the GeoGuard system design satisfies the functional and non-functional requirements identified during requirements analysis.

The review focuses on the system architecture, communication between agents, API interfaces, data validation, and the frontend-backend connection.

## 2. System Architecture Review

GeoGuard follows a multi-agent architecture. The Coordinator Agent receives user requests and directs them to the appropriate specialist agent.

| Component | Responsibility | API Port |
|---|---|---:|
| Coordinator Agent | Understands requests and routes tasks | 8001 |
| Land Use Agent | Classifies satellite images using EuroSAT ResNet18 | 8000 |
| Satellite Data Agent | Searches Sentinel-2 satellite metadata | 8002 |
| Change Detection Agent | Compares satellite images using Siamese U-Net | 8003 |
| React Frontend | Provides the user interface | 5173 |

### Architecture Review Findings

- The Coordinator provides a central request-routing mechanism.
- Specialist agents have separate responsibilities.
- FastAPI endpoints provide communication interfaces.
- The Satellite Data Agent searches satellite metadata through the Copernicus STAC catalogue.
- The Land Use Agent performs image classification.
- The Change Detection Agent compares satellite imagery from two dates.
- The React frontend communicates with the Coordinator API.

**Review result:** The architecture provides a clear separation of responsibilities. Live communication between all agents should also be verified during integration testing.

## 3. Requirements-to-Component Traceability

| Requirement ID | Requirement | Responsible Component | Planned Coverage |
|---|---|---|---|
| FR-01 | Identify user requests | Coordinator | Request classification tests |
| FR-02 | Route requests to specialist agents | Coordinator | Routing and integration tests |
| FR-03 | Classify satellite images | Land Use Agent | Prediction and validation tests |
| FR-04 | Search Sentinel-2 metadata | Satellite Data Agent | Search and parameter validation tests |
| FR-05 | Compare images from different dates | Change Detection Agent | Prediction and input validation tests |
| FR-06 | Validate uploaded files and parameters | Backend agents | Invalid-input tests |
| FR-07 | Handle missing or invalid inputs | Coordinator and specialist agents | Error-handling tests |
| FR-08 | Provide agent health and status | All backend agents | Health endpoint tests |

## 4. Test Coverage Criteria

The following coverage criteria will be used to guide testing:

1. **Functional coverage:** Verify that every major system requirement has at least one corresponding test.
2. **API coverage:** Verify important API endpoints, valid requests, invalid requests, and missing parameters.
3. **Routing coverage:** Verify that the Coordinator can identify and route the three major request types.
4. **Input validation coverage:** Test valid and invalid images, GeoTIFF files, coordinates, dates, and thresholds.
5. **Error-handling coverage:** Verify that the system returns appropriate errors when inputs or required services are unavailable.
6. **Integration coverage:** Verify communication and data exchange between the Coordinator and specialist agents.
7. **Regression coverage:** Re-run existing tests after code changes.

Code coverage percentages will only be reported if a coverage tool is executed and its results are recorded.

## 5. Acceptance Test Plan

Acceptance testing will check whether GeoGuard supports its main user workflows.

| Test ID | User Scenario | Expected Result |
|---|---|---|
| AT-01 | User requests land-use classification | System routes the image to the Land Use Agent and returns a classification result |
| AT-02 | User searches for satellite imagery | System searches Sentinel-2 metadata using the requested location and dates |
| AT-03 | User compares two satellite images | System sends the images to the Change Detection Agent and returns a change result when the model is available |
| AT-04 | User submits an invalid image | System displays an appropriate validation error |
| AT-05 | User submits an incomplete request | System asks for the missing information or returns an appropriate error |
| AT-06 | User checks agent availability | System provides the relevant agent health status |

**Acceptance criteria:** The main workflows should produce the expected results, handle invalid inputs safely, and communicate errors clearly. Actual acceptance results will be recorded during system testing and user acceptance testing.

## 6. Usability Test Design

The usability test will evaluate whether a user can operate GeoGuard without needing technical knowledge of its backend.

The following activities will be evaluated:

- Locate the satellite search functionality.
- Enter a geographical area and date range.
- Upload an image for land-use classification.
- Provide two images or dates for change detection.
- Understand the displayed analysis results.
- Identify errors and understand what action is required.

**Usability success criteria:**

- Users can locate the main functions.
- Input fields and upload instructions are understandable.
- Results are presented clearly.
- Error messages help users understand invalid inputs.
- Navigation between the main features is straightforward.

Actual user feedback will be collected during usability testing.

## 7. Design Review Conclusion

The current GeoGuard architecture separates request coordination, satellite metadata search, land-use classification, and change detection into dedicated components.

The architecture provides a foundation for testing individual components and their interactions. However, successful design review does not prove that every workflow works correctly. API behavior, live agent communication, model availability, and frontend usability must be verified in the subsequent testing stages.

**Stage 2 status:** Design review and test design documented. Execution of the planned tests will take place in later stages.