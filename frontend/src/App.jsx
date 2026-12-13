
import { useEffect, useMemo, useState } from "react";
import {
  MapContainer,
  TileLayer,
  Marker,
  Popup,
  useMap,
} from "react-leaflet";
import L from "leaflet";

import "leaflet/dist/leaflet.css";
import "./App.css";

// ==========================================
// GEOGUARD CONFIGURATION
// ==========================================

const API_URL = "http://127.0.0.1:8001";
const DEFAULT_CENTER = [23.8103, 90.4125];

const MAP_LAYERS = {
  satellite: {
    name: "Satellite Imagery",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles © Esri",
  },
  street: {
    name: "Street Map",
    url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution: "© OpenStreetMap contributors",
  },
  terrain: {
    name: "Terrain",
    url: "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    attribution: "© OpenTopoMap contributors",
  },
};

const orangeMarker = L.divIcon({
  className: "geoguard-marker",
  html: `<div style="width:18px;height:18px;background:#C87535;border:3px solid white;border-radius:50%;box-shadow:0 2px 8px rgba(0,0,0,.35)"></div>`,
  iconSize: [18, 18],
  iconAnchor: [9, 9],
});

// ==========================================
// SHARED UTILITIES
// ==========================================

async function apiRequest(url, options = {}) {
  const response = await fetch(url, options);

  if (!response.ok) {
    let message = `Server error (${response.status})`;

    try {
      const data = await response.clone().json();

      message =
        typeof data.detail === "string"
          ? data.detail
          : JSON.stringify(data.detail || data);
    } catch {
      const responseText = await response.text().catch(() => "");
      if (responseText) message = responseText;
    }

    throw new Error(message);
  }

  return response;
}

function formatBytes(bytes) {
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");

  link.href = url;
  link.download = filename;

  document.body.appendChild(link);
  link.click();
  link.remove();

  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function getCoordinatorDecision(data) {
  return (
    data?.decision ||
    data?.result?.decision ||
    data?.result?.result?.decision ||
    {}
  );
}

function getCoordinatorIntent(data) {
  const decision = getCoordinatorDecision(data);

  return String(
    decision?.intent ||
      data?.intent ||
      data?.result?.intent ||
      ""
  ).toLowerCase();
}

function getCoordinatorSpecialistResult(data) {
  return (
    data?.analysis_result ||
    data?.satellite_results ||
    data?.satellite_images ||
    data?.result?.analysis_result ||
    data?.result?.satellite_results ||
    data?.result?.satellite_images ||
    data?.result?.result ||
    data?.result ||
    data
  );
}

function Icon({ children }) {
  return <span className="gg-icon">{children}</span>;
}

function SectionHeading({ eyebrow, title, description, action }) {
  return (
    <div className="section-heading">
      <div>
        {eyebrow && <div className="section-eyebrow">{eyebrow}</div>}
        <h2>{title}</h2>
        {description && <p>{description}</p>}
      </div>
      {action && <div>{action}</div>}
    </div>
  );
}

function StatusBadge({ children, type = "neutral" }) {
  return (
    <span className={`status-badge ${type}`}>
      <span className="status-dot" />
      {children}
    </span>
  );
}

function Panel({ title, subtitle, action, children }) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h3>{title}</h3>
          {subtitle && <p>{subtitle}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

function MetricCard({ icon, label, value, detail, tone = "orange" }) {
  return (
    <div className="metric-card">
      <div className={`metric-icon ${tone}`}>
        <Icon>{icon}</Icon>
      </div>
      <div className="metric-information">
        <span>{label}</span>
        <h2>{value}</h2>
        <small>{detail}</small>
      </div>
    </div>
  );
}

function FileUpload({
  title,
  description,
  onFile,
  accept = "image/*",
}) {
  const [fileName, setFileName] = useState("");

  function handleFile(event) {
    const selected = event.target.files?.[0];

    if (selected) {
      setFileName(selected.name);
      onFile(selected);
    }
  }

  return (
    <label className="upload-box">
      <input
        type="file"
        accept={accept}
        onChange={handleFile}
        hidden
      />
      <div className="upload-icon">↑</div>
      <h3>{title}</h3>
      <p>{description}</p>
      {fileName ? (
        <span className="uploaded-file">Selected: {fileName}</span>
      ) : (
        <span className="upload-link">Choose a file</span>
      )}
    </label>
  );
}

function ImagePreview({ file, label, emptyText = "No image selected" }) {
  const [src, setSrc] = useState("");

  useEffect(() => {
    if (!file || !file.type?.startsWith("image/")) {
      setSrc("");
      return undefined;
    }

    const objectUrl = URL.createObjectURL(file);
    setSrc(objectUrl);

    return () => URL.revokeObjectURL(objectUrl);
  }, [file]);

  return (
    <div className="image-preview-card">
      <div className="image-preview-heading">
        <span>{label}</span>
        {file && <small>{formatBytes(file.size)}</small>}
      </div>

      {src ? (
        <img src={src} alt={label} />
      ) : (
        <div className="image-preview-empty">
          <span>▧</span>
          <strong>{file ? "GeoTIFF selected" : emptyText}</strong>
          <small>{file ? file.name : "Image preview will appear here"}</small>
        </div>
      )}

      {file && (
        <div className="image-preview-filename" title={file.name}>
          {file.name}
        </div>
      )}
    </div>
  );
}

function Notice({ message, type = "info" }) {
  if (!message) return null;

  return (
    <div className={`notice-message notice-${type}`}>
      {message}
    </div>
  );
}

function LoadingButton({ loading, children, onClick }) {
  return (
    <button
      type="button"
      className="primary-button"
      onClick={onClick}
      disabled={loading}
    >
      {loading ? "Processing..." : children}
    </button>
  );
}

function WorkflowSteps({ steps, active = 0 }) {
  return (
    <div className="workflow-steps">
      {steps.map((step, index) => (
        <div
          className={`workflow-step ${
            index < active ? "complete" : ""
          } ${index === active ? "current" : ""}`}
          key={step}
        >
          <span>
            {index < active ? "✓" : String(index + 1).padStart(2, "0")}
          </span>
          <small>{step}</small>
        </div>
      ))}
    </div>
  );
}

// ==========================================
// MAP COMPONENTS
// ==========================================

function MapController({ position }) {
  const map = useMap();

  useEffect(() => {
    if (position) {
      map.flyTo(position, 12, { duration: 1.2 });
    }
  }, [position, map]);

  return null;
}

function GeoMap({
  position,
  setPosition,
  layer,
  setLayer,
  fullHeight = false,
}) {
  const [search, setSearch] = useState("");
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState("");

  const currentLayer = MAP_LAYERS[layer] || MAP_LAYERS.satellite;

  async function searchLocation(event) {
    event.preventDefault();

    if (!search.trim()) return;

    const coordinates = search.split(",").map(Number);

    if (
      coordinates.length === 2 &&
      coordinates.every(Number.isFinite) &&
      Math.abs(coordinates[0]) <= 90 &&
      Math.abs(coordinates[1]) <= 180
    ) {
      setPosition(coordinates);
      setError("");
      return;
    }

    setSearching(true);
    setError("");

    try {
      const response = await fetch(
        `https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(search)}`
      );

      if (!response.ok) {
        throw new Error("Location search failed.");
      }

      const results = await response.json();

      if (!results.length) {
        throw new Error("Location not found. Try another search.");
      }

      setPosition([
        Number(results[0].lat),
        Number(results[0].lon),
      ]);
    } catch (err) {
      setError(err.message || "Unable to search for this location.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className={`map-panel ${fullHeight ? "map-full" : ""}`}>
      <div className="map-toolbar">
        <div className="map-layer-selector">
          <span>◈</span>
          <select
            value={layer}
            onChange={(event) => setLayer(event.target.value)}
          >
            {Object.entries(MAP_LAYERS).map(([key, item]) => (
              <option key={key} value={key}>
                {item.name}
              </option>
            ))}
          </select>
        </div>

        <div className="map-toolbar-actions">
          <button
            type="button"
            className="text-button"
            onClick={() => setPosition(DEFAULT_CENTER)}
          >
            Reset view
          </button>
          <StatusBadge type="success">Interactive map</StatusBadge>
        </div>
      </div>

      <form className="map-search" onSubmit={searchLocation}>
        <input
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search a place or enter latitude, longitude..."
        />
        <button className="primary-button" disabled={searching}>
          {searching ? "Searching..." : "Find location"}
        </button>
      </form>

      <Notice message={error} type="error" />

      <div className="map-visual">
        <MapContainer
          center={position}
          zoom={12}
          scrollWheelZoom
          style={{ height: "100%", width: "100%" }}
        >
          <TileLayer
            attribution={currentLayer.attribution}
            url={currentLayer.url}
          />

          <MapController position={position} />

          <Marker
            position={position}
            icon={orangeMarker}
            draggable
            eventHandlers={{
              dragend: (event) => {
                const point = event.target.getLatLng();
                setPosition([point.lat, point.lng]);
              },
            }}
          >
            <Popup>
              <strong>Selected monitoring location</strong>
              <br />
              GeoGuard observation point
            </Popup>
          </Marker>
        </MapContainer>
      </div>

      <div className="map-footer">
        <span>
          <small>LATITUDE</small>
          <strong>{position[0].toFixed(5)}</strong>
        </span>
        <span>
          <small>LONGITUDE</small>
          <strong>{position[1].toFixed(5)}</strong>
        </span>
        <span>
          <small>BASE LAYER</small>
          <strong>{currentLayer.name}</strong>
        </span>
        <span className="map-footer-hint">
          Drag marker to update location
        </span>
      </div>
    </div>
  );
}

// ==========================================
// DASHBOARD
// ==========================================

function Dashboard({
  position,
  setPosition,
  layer,
  setLayer,
  navigate,
  results,
}) {
  return (
    <>
      <div className="welcome-banner">
        <div>
          <div className="welcome-label">GEOGUARD WORKSPACE</div>
          <h1>Earth Intelligence Center</h1>
          <p>
            Explore satellite imagery, classify land use, and monitor
            geographical changes using AI-powered analysis.
          </p>
          <div className="welcome-tags">
            <span>Earth observation</span>
            <span>AI-powered geospatial analysis</span>
          </div>
        </div>

        <div className="welcome-status">
          <StatusBadge type="success">Backend integrated</StatusBadge>
          <span>Gemini + LangGraph Coordinator</span>
        </div>
      </div>

      <div className="overview-stats">
        <MetricCard
          icon="⌖"
          label="Selected latitude"
          value={position[0].toFixed(3)}
          detail="Current map location"
          tone="orange"
        />
        <MetricCard
          icon="◈"
          label="Selected longitude"
          value={position[1].toFixed(3)}
          detail="Current map location"
          tone="teal"
        />
        <MetricCard
          icon="▦"
          label="Land-use analyses"
          value={results.landUse ? "1" : "0"}
          detail="Completed in this session"
          tone="green"
        />
        <MetricCard
          icon="▣"
          label="Change analyses"
          value={results.change ? "1" : "0"}
          detail="Completed in this session"
          tone="orange"
        />
      </div>

      <SectionHeading
        eyebrow="MONITORING CONSOLE"
        title="Area of interest"
        description="Select a geographical area for satellite imagery search and analysis."
      />

      <div className="dashboard-grid">
        <div className="dashboard-map-column">
          <GeoMap
            position={position}
            setPosition={setPosition}
            layer={layer}
            setLayer={setLayer}
          />
        </div>

        <div className="dashboard-side-column">
          <Panel
            title="AI analysis status"
            subtitle="Latest completed operations"
          >
            <div className="assessment-list">
              <div>
                <span>Land-use classification</span>
                <StatusBadge type={results.landUse ? "success" : "neutral"}>
                  {results.landUse ? "Completed" : "Not run"}
                </StatusBadge>
              </div>
              <div>
                <span>Satellite search</span>
                <StatusBadge type={results.satellite ? "success" : "neutral"}>
                  {results.satellite ? "Completed" : "Not run"}
                </StatusBadge>
              </div>
              <div>
                <span>Change detection</span>
                <StatusBadge type={results.change ? "success" : "neutral"}>
                  {results.change ? "Completed" : "Not run"}
                </StatusBadge>
              </div>
            </div>
          </Panel>

          <Panel title="Quick actions" subtitle="Start an analysis">
            {[
              ["◈", "Search satellite imagery", "Find Sentinel-2 scenes", "satellite"],
              ["▦", "Classify land use", "Run the EuroSAT model", "satellite"],
              ["▣", "Compare satellite images", "Run change detection", "change"],
              ["▤", "Generate report", "Export analysis information", "reports"],
            ].map(([icon, title, detail, page]) => (
              <button
                type="button"
                className="quick-action"
                key={title}
                onClick={() => navigate(page)}
              >
                <span className="quick-action-icon">{icon}</span>
                <span>
                  <strong>{title}</strong>
                  <small>{detail}</small>
                </span>
                <span>→</span>
              </button>
            ))}
          </Panel>
        </div>
      </div>
    </>
  );
}

// ==========================================
// SATELLITE SEARCH
// ==========================================

function SatelliteSearch({ position, onResult }) {
  const [startDate, setStartDate] = useState("2025-01-01");
  const [endDate, setEndDate] = useState("2025-12-31");
  const [cloudCover, setCloudCover] = useState(20);
  const [limit, setLimit] = useState(10);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [data, setData] = useState(null);

  async function searchSatellite(event) {
    event.preventDefault();
    setError("");
    setData(null);

    if (startDate > endDate) {
      setError("The start date must be before the end date.");
      return;
    }

    const lat = position[0];
    const lon = position[1];
    const radius = 0.05;

    const payload = {
      bbox: [
        Math.max(-180, lon - radius),
        Math.max(-90, lat - radius),
        Math.min(180, lon + radius),
        Math.min(90, lat + radius),
      ],
      start_date: startDate,
      end_date: endDate,
      max_cloud_cover: Number(cloudCover),
      limit: Number(limit),
    };

    setLoading(true);

    try {
      const response = await apiRequest(
        `${API_URL}/coordinator/search-satellite`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );

      const result = await response.json();

      setData(result);
      onResult?.(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const satelliteData =
    data?.satellite_images
      ? data
      : data?.result?.satellite_images
        ? data.result
        : data?.satellite_results
          ? data
          : data?.result?.satellite_results
            ? data.result
            : data?.result || data;

  const scenes =
    satelliteData?.satellite_images ||
    satelliteData?.features ||
    satelliteData?.results ||
    satelliteData?.items ||
    [];

  return (
    <Panel
      title="Sentinel-2 imagery search"
      subtitle="Search the Copernicus satellite catalogue around your selected map location"
    >
      <form onSubmit={searchSatellite}>
        <div className="form-grid-two">
          <label className="form-field">
            <span>Start date</span>
            <input
              className="form-control"
              type="date"
              value={startDate}
              onChange={(event) => setStartDate(event.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>End date</span>
            <input
              className="form-control"
              type="date"
              value={endDate}
              onChange={(event) => setEndDate(event.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Maximum cloud cover (%)</span>
            <input
              className="form-control"
              type="number"
              min="0"
              max="100"
              value={cloudCover}
              onChange={(event) => setCloudCover(event.target.value)}
            />
          </label>

          <label className="form-field">
            <span>Maximum results</span>
            <select
              className="form-control"
              value={limit}
              onChange={(event) => setLimit(event.target.value)}
            >
              <option value="5">5 scenes</option>
              <option value="10">10 scenes</option>
              <option value="20">20 scenes</option>
              <option value="50">50 scenes</option>
            </select>
          </label>
        </div>

        <div className="input-guidance">
          <strong>Search area</strong>
          <span>
            Latitude: {position[0].toFixed(5)} · Longitude:{" "}
            {position[1].toFixed(5)}. Move the marker on the map to change
            the search area.
          </span>
        </div>

        <button className="primary-button" disabled={loading}>
          {loading ? "Searching Sentinel-2..." : "Search satellite imagery →"}
        </button>
      </form>

      <Notice message={error} type="error" />

      {data && (
        <div className="analysis-result">
          <StatusBadge type="success">Search completed</StatusBadge>
          <h3>Satellite search response</h3>
          <p>
            The Satellite Data Agent returned catalogue information.
            This search retrieves metadata; it does not download satellite images.
          </p>

          {scenes.length > 0 && (
            <p>
              Returned scene records: <strong>{scenes.length}</strong>
            </p>
          )}

          <pre className="report-preview">
            {JSON.stringify(satelliteData, null, 2)}
          </pre>
        </div>
      )}
    </Panel>
  );
}

// ==========================================
// LAND-USE CLASSIFICATION
// ==========================================

function LandUseAnalysis({ onResult }) {
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  async function classifyImage() {
    if (!file) {
      setError("Please select a satellite image first.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const formData = new FormData();
      formData.append("file", file);

      const response = await apiRequest(
        `${API_URL}/coordinator/analyze-land-use`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      setResult(data);
      onResult?.(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="analysis-layout">
      <div className="analysis-main-column">
        <Panel
          title="Land-use classification"
          subtitle="Upload an image and run the trained EuroSAT classification model"
          action={<StatusBadge type="success">Model connected</StatusBadge>}
        >
          <WorkflowSteps
            steps={["Upload image", "Run model", "Review prediction"]}
            active={result ? 2 : file ? 1 : 0}
          />

          <FileUpload
            title="Upload satellite image"
            description="Choose a JPG, PNG, WEBP, or TIFF image."
            accept=".jpg,.jpeg,.png,.webp,.tif,.tiff"
            onFile={(selected) => {
              setFile(selected);
              setResult(null);
              setError("");
            }}
          />

          {file && (
            <div className="selected-file-row">
              <span className="selected-file-icon">▧</span>
              <div>
                <strong>{file.name}</strong>
                <small>{formatBytes(file.size)}</small>
              </div>
              <StatusBadge type="success">Ready</StatusBadge>
            </div>
          )}

          <div className="input-guidance">
            <strong>Model information</strong>
            <span>
              The current model performs image-level land-use classification.
              It predicts a dominant class for the uploaded image; it does
              not create a pixel-level segmentation map.
            </span>
          </div>

          <LoadingButton loading={loading} onClick={classifyImage}>
            Run land-use classification →
          </LoadingButton>

          <Notice message={error} type="error" />
        </Panel>

        <Panel
          title="Classification output"
          subtitle="Prediction returned by the Land-use Classification Agent"
        >
          {!result ? (
            <div className="results-placeholder">
              <div className="results-placeholder-icon">◈</div>
              <div>
                <strong>No classification result yet</strong>
                <p>
                  Upload a satellite image and run the model to see
                  the predicted land-use class.
                </p>
              </div>
            </div>
          ) : (
            <div className="analysis-result">
              <StatusBadge type="success">Inference completed</StatusBadge>
              <h3>Model response</h3>
              <pre className="report-preview">
                {JSON.stringify(result, null, 2)}
              </pre>
              <button
                className="secondary-button"
                onClick={() =>
                  downloadBlob(
                    new Blob([JSON.stringify(result, null, 2)], {
                      type: "application/json",
                    }),
                    "GeoGuard_LandUse_Result.json"
                  )
                }
              >
                Download prediction JSON ↓
              </button>
            </div>
          )}
        </Panel>
      </div>

      <aside className="analysis-side-column">
        <Panel title="Image preview" subtitle="Selected input image">
          <ImagePreview file={file} label="Satellite input" />
        </Panel>

        <Panel title="Model status" subtitle="Land-use agent">
          <div className="status-list">
            <div>
              <span>Coordinator</span>
              <StatusBadge type="success">Connected</StatusBadge>
            </div>
            <div>
              <span>EuroSAT model</span>
              <StatusBadge type="success">Configured</StatusBadge>
            </div>
            <div>
              <span>Image selected</span>
              <StatusBadge type={file ? "success" : "warning"}>
                {file ? "Ready" : "Pending"}
              </StatusBadge>
            </div>
            <div>
              <span>Prediction</span>
              <StatusBadge type={result ? "success" : "neutral"}>
                {result ? "Available" : "Waiting"}
              </StatusBadge>
            </div>
          </div>
        </Panel>
      </aside>
    </div>
  );
}

// ==========================================
// SATELLITE WORKSPACE
// ==========================================

function SatelliteAnalysis({
  position,
  onSatelliteResult,
  onLandUseResult,
}) {
  const [tab, setTab] = useState("search");

  return (
    <>
      <SectionHeading
        eyebrow="SATELLITE INTELLIGENCE"
        title="Satellite analysis"
        description="Search historical Sentinel-2 imagery or classify an uploaded satellite image."
        action={<StatusBadge type="success">Backend connected</StatusBadge>}
      />

      <div className="analysis-type-grid">
        <button
          className={`analysis-type-card ${tab === "search" ? "selected" : ""}`}
          onClick={() => setTab("search")}
        >
          <span>◈</span>
          <strong>Satellite search</strong>
          <small>Find imagery by location and date</small>
        </button>

        <button
          className={`analysis-type-card ${tab === "landuse" ? "selected" : ""}`}
          onClick={() => setTab("landuse")}
        >
          <span>▦</span>
          <strong>Land-use classification</strong>
          <small>Run the trained EuroSAT model</small>
        </button>
      </div>

      {tab === "search" ? (
        <SatelliteSearch
          position={position}
          onResult={onSatelliteResult}
        />
      ) : (
        <LandUseAnalysis onResult={onLandUseResult} />
      )}
    </>
  );
}

// ==========================================
// CHANGE DETECTION
// ==========================================

function ChangeDetection({ onResult }) {
  const [before, setBefore] = useState(null);
  const [after, setAfter] = useState(null);
  const [threshold, setThreshold] = useState(0.5);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [resultUrl, setResultUrl] = useState("");
  const [resultHeaders, setResultHeaders] = useState({});

  useEffect(() => {
    return () => {
      if (resultUrl) URL.revokeObjectURL(resultUrl);
    };
  }, [resultUrl]);

  async function runChangeDetection() {
    setError("");
    setResultHeaders({});

    if (!before || !after) {
      setError("Please upload both GeoTIFF images.");
      return;
    }

    if (before.name === after.name) {
      setError("Please select two different image files.");
      return;
    }

    if (
      !before.name.toLowerCase().endsWith(".tif") &&
      !before.name.toLowerCase().endsWith(".tiff")
    ) {
      setError("The earlier image must be a GeoTIFF file.");
      return;
    }

    if (
      !after.name.toLowerCase().endsWith(".tif") &&
      !after.name.toLowerCase().endsWith(".tiff")
    ) {
      setError("The later image must be a GeoTIFF file.");
      return;
    }

    setLoading(true);

    try {
      const formData = new FormData();
      formData.append("date1", before);
      formData.append("date2", after);
      formData.append("threshold", String(threshold));

      const response = await apiRequest(
        `${API_URL}/coordinator/analyze-change`,
        {
          method: "POST",
          body: formData,
        }
      );

      const blob = await response.blob();

      if (!blob.type.includes("image")) {
        throw new Error("The change detection service did not return an image.");
      }

      const url = URL.createObjectURL(blob);
      setResultUrl(url);

      const headers = {};
      response.headers.forEach((value, key) => {
        if (key.toLowerCase().startsWith("x-")) {
          headers[key] = value;
        }
      });

      setResultHeaders(headers);

      onResult?.({
        filename: "GeoGuard_Change_Detection_Mask.png",
        headers,
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <SectionHeading
        eyebrow="TEMPORAL SATELLITE ANALYSIS"
        title="Change detection"
        description="Compare two Sentinel-2 GeoTIFF scenes and generate a pixel-level change mask."
        action={<StatusBadge type="success">Model connected</StatusBadge>}
      />

      <WorkflowSteps
        steps={["Earlier scene", "Later scene", "Run model", "Inspect output"]}
        active={resultUrl ? 3 : before && after ? 2 : before || after ? 1 : 0}
      />

      <div className="change-upload-grid">
        <Panel
          title="01 · Earlier image"
          subtitle="Baseline GeoTIFF observation"
        >
          <FileUpload
            title="Upload earlier GeoTIFF"
            description="Select the earlier 13-band .tif or .tiff file."
            accept=".tif,.tiff"
            onFile={(file) => {
              setBefore(file);
              setResultUrl("");
              setResultHeaders({});
              setError("");
            }}
          />
          <ImagePreview
            file={before}
            label="Earlier scene"
            emptyText="No earlier scene"
          />
        </Panel>

        <Panel
          title="02 · Later image"
          subtitle="Recent GeoTIFF observation"
        >
          <FileUpload
            title="Upload later GeoTIFF"
            description="Select the later 13-band .tif or .tiff file."
            accept=".tif,.tiff"
            onFile={(file) => {
              setAfter(file);
              setResultUrl("");
              setResultHeaders({});
              setError("");
            }}
          />
          <ImagePreview
            file={after}
            label="Later scene"
            emptyText="No later scene"
          />
        </Panel>
      </div>

      <Panel
        title="03 · Model configuration"
        subtitle="Configure the prediction threshold before processing"
      >
        <label className="form-field">
          <span>Change detection threshold: {Number(threshold).toFixed(2)}</span>
          <input
            type="range"
            min="0.1"
            max="0.9"
            step="0.05"
            value={threshold}
            onChange={(event) => setThreshold(Number(event.target.value))}
          />
        </label>

        <div className="input-guidance">
          <strong>Important input requirement</strong>
          <span>
            Both files must be compatible 13-band GeoTIFF scenes covering
            the same geographical area, using the model's expected band order.
            Ordinary JPG or PNG images are not valid inputs for this model.
          </span>
        </div>

        <LoadingButton loading={loading} onClick={runChangeDetection}>
          Run change detection →
        </LoadingButton>

        <Notice message={error} type="error" />
      </Panel>

      <Panel
        title="04 · Change detection result"
        subtitle="Output generated by the Siamese U-Net model"
      >
        {resultUrl ? (
          <div className="analysis-result">
            <StatusBadge type="success">Change mask generated</StatusBadge>
            <h3>Predicted change mask</h3>
            <img
              src={resultUrl}
              alt="Change detection output mask"
              className="change-result-image"
            />

            <div className="status-list">
              {Object.entries(resultHeaders).map(([key, value]) => (
                <div key={key}>
                  <span>{key}</span>
                  <strong>{value}</strong>
                </div>
              ))}
            </div>

            <button
              className="primary-button"
              onClick={() =>
                fetch(resultUrl)
                  .then((response) => response.blob())
                  .then((blob) =>
                    downloadBlob(blob, "GeoGuard_Change_Mask.png")
                  )
              }
            >
              Download change mask ↓
            </button>
          </div>
        ) : (
          <div className="results-placeholder">
            <div className="results-placeholder-icon">▣</div>
            <div>
              <strong>No change mask generated</strong>
              <p>
                Upload two valid GeoTIFF images and run the model
                to see the change detection result here.
              </p>
            </div>
          </div>
        )}
      </Panel>
    </>
  );
}

// ==========================================
// GEMINI + LANGGRAPH COORDINATOR
// ==========================================

function CoordinatorAssistant({ onResult }) {
  const [message, setMessage] = useState("");
  const [file, setFile] = useState(null);
  const [date1, setDate1] = useState(null);
  const [date2, setDate2] = useState(null);
  const [threshold, setThreshold] = useState(0.5);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [response, setResponse] = useState(null);
  const [resultImage, setResultImage] = useState("");
  const [resultHeaders, setResultHeaders] = useState({});

  useEffect(() => {
    return () => {
      if (resultImage) {
        URL.revokeObjectURL(resultImage);
      }
    };
  }, [resultImage]);

  async function submitRequest(event) {
    event.preventDefault();

    if (message.trim().length < 3) {
      setError("Please describe your geospatial task.");
      return;
    }

    if (Boolean(date1) !== Boolean(date2)) {
      setError(
        "For change detection, upload both the earlier and later GeoTIFF files."
      );
      return;
    }

    setLoading(true);
    setError("");
    setResponse(null);
    setResultHeaders({});

    if (resultImage) {
      URL.revokeObjectURL(resultImage);
      setResultImage("");
    }

    try {
      const formData = new FormData();

      formData.append("message", message.trim());
      formData.append("threshold", String(threshold));

      if (file) formData.append("file", file);
      if (date1) formData.append("date1", date1);
      if (date2) formData.append("date2", date2);

      const result = await apiRequest(
        `${API_URL}/coordinator/understand-request`,
        {
          method: "POST",
          body: formData,
        }
      );

      const contentType = result.headers.get("content-type") || "";

      if (contentType.includes("image/")) {
        const blob = await result.blob();
        const imageUrl = URL.createObjectURL(blob);

        setResultImage(imageUrl);

        const headers = {};
        result.headers.forEach((value, key) => {
          if (key.toLowerCase().startsWith("x-")) {
            headers[key] = value;
          }
        });

        setResultHeaders(headers);

        const imageResult = {
          status: "completed",
          task: "Change detection",
          delegated_agent: "Change Detection Agent",
          headers,
          filename: "GeoGuard_Change_Detection_Mask.png",
        };

        setResponse(imageResult);
        onResult?.({ change: imageResult });
      } else {
        const data = await result.json();

        setResponse(data);

        const detectedIntent = getCoordinatorIntent(data);
        const specialistResult = getCoordinatorSpecialistResult(data);

        if (
          detectedIntent === "land_use" ||
          detectedIntent === "land-use"
        ) {
          onResult?.({ landUse: specialistResult });
        } else if (
          detectedIntent === "satellite_search" ||
          detectedIntent === "satellite"
        ) {
          onResult?.({ satellite: specialistResult });
        } else if (
          detectedIntent === "change_detection" ||
          detectedIntent === "change"
        ) {
          onResult?.({ change: specialistResult });
        }
      }
    } catch (err) {
      setError(err.message || "Coordinator request failed.");
    } finally {
      setLoading(false);
    }
  }

  function resetInputs() {
    if (resultImage) {
      URL.revokeObjectURL(resultImage);
    }

    setMessage("");
    setFile(null);
    setDate1(null);
    setDate2(null);
    setThreshold(0.5);
    setResponse(null);
    setResultImage("");
    setResultHeaders({});
    setError("");
  }

  const decision = getCoordinatorDecision(response);
  const intent = getCoordinatorIntent(response);

  const agentName =
    response?.delegated_agent ||
    response?.selected_agent ||
    response?.routing?.selected_agent ||
    response?.result?.delegated_agent ||
    response?.result?.selected_agent ||
    response?.result?.routing?.selected_agent ||
    response?.result?.result?.routing?.selected_agent ||
    (intent === "land_use" || intent === "land-use"
      ? "Land-use Classification Agent"
      : intent === "satellite_search" || intent === "satellite"
        ? "Satellite Data Agent"
        : intent === "change_detection" || intent === "change"
          ? "Change Detection Agent"
          : "Awaiting selection");

  const responseMessage =
    response?.message ||
    response?.result?.message ||
    response?.result?.result?.message;

  const responseStatus =
    response?.status ||
    response?.result?.status ||
    "Request processed";

  function useExample(example) {
    setMessage(example);
    setError("");
  }

  return (
    <>
      <SectionHeading
        eyebrow="MULTI-AGENT INTELLIGENCE"
        title="GeoGuard AI Coordinator"
        description="Describe a geospatial task and let Gemini + LangGraph identify and coordinate the appropriate specialist."
        action={<StatusBadge type="success">Gemini + LangGraph</StatusBadge>}
      />

      <div className="analysis-layout">
        <div className="analysis-main-column">
          <Panel
            title="Describe your task"
            subtitle="Enter your request in natural language."
          >
            <form onSubmit={submitRequest}>
              <label className="form-field">
                <span>What would you like GeoGuard to do?</span>
                <textarea
                  className="form-control"
                  rows={5}
                  maxLength={2000}
                  value={message}
                  onChange={(event) => setMessage(event.target.value)}
                  placeholder="Describe the geographical or satellite analysis you want to perform..."
                  required
                />
              </label>

              <div className="input-guidance">
                <strong>Supported tasks</strong>
                <span>
                  Sentinel-2 imagery search, land-use classification,
                  and satellite change detection.
                </span>
              </div>

              <div className="coordinator-example-list">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() =>
                    useExample(
                      "Classify this satellite image and identify its dominant land-use category."
                    )
                  }
                >
                  Land-use example
                </button>

                <button
                  type="button"
                  className="secondary-button"
                  onClick={() =>
                    useExample(
                      "Compare these two satellite images from different dates and identify geographical changes."
                    )
                  }
                >
                  Change detection example
                </button>

                <button
                  type="button"
                  className="secondary-button"
                  onClick={() =>
                    useExample(
                      "Search Sentinel-2 imagery for bbox [90.30, 23.70, 90.40, 23.80] from 2025-01-01 to 2025-03-31 with maximum cloud cover of 20 percent."
                    )
                  }
                >
                  Satellite search example
                </button>
              </div>

              <div className="divider" />

              <h3>Upload required data</h3>
              <p>
                Attach the input files required for the task. You do not
                need to upload files for a satellite catalogue search.
              </p>

              <label className="form-field">
                <span>Single image — land-use classification</span>
                <input
                  className="form-control"
                  type="file"
                  accept=".jpg,.jpeg,.png,.webp,.tif,.tiff"
                  onChange={(event) => {
                    setFile(event.target.files?.[0] || null);
                  }}
                />
                {file && (
                  <small>
                    Selected: {file.name} ({formatBytes(file.size)})
                  </small>
                )}
              </label>

              <div className="form-grid-two">
                <label className="form-field">
                  <span>Earlier GeoTIFF — change detection</span>
                  <input
                    className="form-control"
                    type="file"
                    accept=".tif,.tiff"
                    onChange={(event) =>
                      setDate1(event.target.files?.[0] || null)
                    }
                  />
                  {date1 && <small>{date1.name}</small>}
                </label>

                <label className="form-field">
                  <span>Later GeoTIFF — change detection</span>
                  <input
                    className="form-control"
                    type="file"
                    accept=".tif,.tiff"
                    onChange={(event) =>
                      setDate2(event.target.files?.[0] || null)
                    }
                  />
                  {date2 && <small>{date2.name}</small>}
                </label>
              </div>

              <label className="form-field">
                <span>
                  Change detection threshold: {threshold.toFixed(2)}
                </span>
                <input
                  type="range"
                  min="0.1"
                  max="0.9"
                  step="0.05"
                  value={threshold}
                  onChange={(event) =>
                    setThreshold(Number(event.target.value))
                  }
                />
              </label>

              <div className="input-guidance">
                <strong>Input requirements</strong>
                <span>
                  Satellite search: include a bounding box in the format
                  [min_lon, min_lat, max_lon, max_lat] and start/end dates
                  in YYYY-MM-DD format. Land-use: attach one satellite
                  image. Change detection: attach two compatible 13-band
                  GeoTIFFs covering the same area on different dates.
                </span>
              </div>

              <div className="report-action-row">
                <button
                  type="submit"
                  className="primary-button"
                  disabled={loading}
                >
                  {loading ? "Coordinator processing..." : "Execute AI request →"}
                </button>

                <button
                  type="button"
                  className="secondary-button"
                  onClick={resetInputs}
                  disabled={loading}
                >
                  Reset
                </button>
              </div>
            </form>

            <Notice message={error} type="error" />
          </Panel>

          <Panel
            title="Coordinator execution result"
            subtitle="Decision and specialist response"
          >
            {!response ? (
              <div className="results-placeholder">
                <div className="results-placeholder-icon">✳</div>
                <div>
                  <strong>Waiting for an AI request</strong>
                  <p>
                    Submit a task to see the Coordinator decision,
                    selected specialist, and returned analysis.
                  </p>
                </div>
              </div>
            ) : (
              <div className="analysis-result">
                <StatusBadge
                  type={
                    responseStatus === "completed" ||
                    responseStatus === "request_processed"
                      ? "success"
                      : responseStatus === "awaiting_input"
                        ? "warning"
                        : "neutral"
                  }
                >
                  {responseStatus}
                </StatusBadge>

                <h3>Selected specialist</h3>

                <div className="input-guidance">
                  <strong>{agentName}</strong>
                  <span>
                    Detected intent:{" "}
                    {intent || response.task || "Not provided"}
                  </span>
                </div>

                {decision?.explanation && (
                  <p>{decision.explanation}</p>
                )}

                {decision?.clarification && (
                  <Notice
                    message={decision.clarification}
                    type="info"
                  />
                )}

                {responseMessage && (
                  <Notice message={responseMessage} type="info" />
                )}

                {resultImage && (
                  <div className="analysis-result">
                    <h3>Generated change mask</h3>
                    <img
                      src={resultImage}
                      alt="GeoGuard change detection mask"
                      className="change-result-image"
                    />

                    {Object.keys(resultHeaders).length > 0 && (
                      <div className="status-list">
                        {Object.entries(resultHeaders).map(([key, value]) => (
                          <div key={key}>
                            <span>{key}</span>
                            <strong>{value}</strong>
                          </div>
                        ))}
                      </div>
                    )}

                    <button
                      type="button"
                      className="primary-button"
                      onClick={() =>
                        fetch(resultImage)
                          .then((res) => res.blob())
                          .then((blob) =>
                            downloadBlob(blob, "GeoGuard_Change_Mask.png")
                          )
                      }
                    >
                      Download change mask ↓
                    </button>
                  </div>
                )}

                <h3>Full Coordinator response</h3>
                <pre className="report-preview">
                  {JSON.stringify(response, null, 2)}
                </pre>

                <button
                  type="button"
                  className="secondary-button"
                  onClick={() =>
                    downloadBlob(
                      new Blob([JSON.stringify(response, null, 2)], {
                        type: "application/json",
                      }),
                      "GeoGuard_Coordinator_Result.json"
                    )
                  }
                >
                  Download execution report ↓
                </button>
              </div>
            )}
          </Panel>
        </div>

        <aside className="analysis-side-column">
          <Panel
            title="Agent architecture"
            subtitle="Available specialist agents"
          >
            <div className="status-list">
              <div>
                <span>Gemini Coordinator</span>
                <StatusBadge type="success">Configured</StatusBadge>
              </div>
              <div>
                <span>LangGraph routing</span>
                <StatusBadge type="success">Configured</StatusBadge>
              </div>
              <div>
                <span>Satellite Data Agent</span>
                <StatusBadge type="success">Configured</StatusBadge>
              </div>
              <div>
                <span>Land-use Agent</span>
                <StatusBadge type="success">Configured</StatusBadge>
              </div>
              <div>
                <span>Change Detection Agent</span>
                <StatusBadge type="success">Configured</StatusBadge>
              </div>
            </div>
          </Panel>

          <Panel
            title="Execution workflow"
            subtitle="How the multi-agent system works"
          >
            <div className="assessment-list">
              <div>
                <span>01. Receive user request</span>
                <StatusBadge type="success">Step 1</StatusBadge>
              </div>
              <div>
                <span>02. Understand user intent</span>
                <StatusBadge type="success">Step 2</StatusBadge>
              </div>
              <div>
                <span>03. Select specialist agent</span>
                <StatusBadge type="success">Step 3</StatusBadge>
              </div>
              <div>
                <span>04. Execute available analysis</span>
                <StatusBadge type="success">Step 4</StatusBadge>
              </div>
              <div>
                <span>05. Return result</span>
                <StatusBadge type="success">Step 5</StatusBadge>
              </div>
            </div>
          </Panel>

          <Panel
            title="How to use the Coordinator"
            subtitle="Examples of valid requests"
          >
            <div className="assessment-list">
              <div>
                <strong>Satellite search</strong>
                <p>
                  Include an explicit bounding box and date range.
                </p>
              </div>
              <div>
                <strong>Land-use classification</strong>
                <p>
                  Attach one satellite image and describe the task.
                </p>
              </div>
              <div>
                <strong>Change detection</strong>
                <p>
                  Attach two compatible 13-band GeoTIFF files.
                </p>
              </div>
            </div>
          </Panel>

          <Notice
            type="info"
            message="The Coordinator identifies the task and routes it to a specialist. The specialist must receive the required input data before it can execute the analysis."
          />
        </aside>
      </div>
    </>
  );
}

// ==========================================
// REPORTS
// ==========================================

function Reports({ position, layer, results }) {
  const [title, setTitle] = useState("GeoGuard Monitoring Report");

  function buildReport() {
    return `GEOGUARD EARTH INTELLIGENCE
${title}
Generated: ${new Date().toLocaleString()}

SELECTED LOCATION
Latitude: ${position[0]}
Longitude: ${position[1]}
Map layer: ${MAP_LAYERS[layer].name}

LAND-USE CLASSIFICATION
${results.landUse ? JSON.stringify(results.landUse, null, 2) : "No completed analysis in this session."}

SATELLITE SEARCH
${results.satellite ? JSON.stringify(results.satellite, null, 2) : "No completed search in this session."}

CHANGE DETECTION
${results.change ? JSON.stringify(results.change, null, 2) : "No completed analysis in this session."}

LIMITATIONS
This report contains the results available in the current browser session.
Model predictions should be interpreted with their validation limitations.
Satellite search metadata does not mean the imagery has been downloaded.

END OF REPORT`;
  }

  function downloadReport() {
    downloadBlob(
      new Blob([buildReport()], {
        type: "text/plain;charset=utf-8",
      }),
      "GeoGuard_Monitoring_Report.txt"
    );
  }

  function downloadJson() {
    downloadBlob(
      new Blob([JSON.stringify(results, null, 2)], {
        type: "application/json",
      }),
      "GeoGuard_Analysis_Results.json"
    );
  }

  return (
    <>
      <SectionHeading
        eyebrow="MANAGEMENT / DOCUMENT CENTER"
        title="Reports & exports"
        description="Export the analysis results collected during this browser session."
        action={<StatusBadge type="success">Export available</StatusBadge>}
      />

      <Panel title="Report configuration" subtitle="Prepare your report">
        <label className="form-field">
          <span>Report title</span>
          <input
            className="form-control"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
          />
        </label>

        <div className="report-action-row">
          <button className="primary-button" onClick={downloadReport}>
            Download text report ↓
          </button>
          <button className="secondary-button" onClick={downloadJson}>
            Download JSON results ↓
          </button>
          <button
            className="secondary-button"
            onClick={() => window.print()}
          >
            Print / Save as PDF
          </button>
        </div>
      </Panel>

      <Panel
        title="Current session results"
        subtitle="Results are retained while this page remains open"
      >
        <div className="status-list">
          <div>
            <span>Satellite search</span>
            <StatusBadge type={results.satellite ? "success" : "neutral"}>
              {results.satellite ? "Available" : "Not run"}
            </StatusBadge>
          </div>
          <div>
            <span>Land-use classification</span>
            <StatusBadge type={results.landUse ? "success" : "neutral"}>
              {results.landUse ? "Available" : "Not run"}
            </StatusBadge>
          </div>
          <div>
            <span>Change detection</span>
            <StatusBadge type={results.change ? "success" : "neutral"}>
              {results.change ? "Available" : "Not run"}
            </StatusBadge>
          </div>
        </div>

        <pre className="report-preview">{buildReport()}</pre>
      </Panel>
    </>
  );
}

// ==========================================
// MAIN APPLICATION
// ==========================================

export default function App() {
  const [activePage, setActivePage] = useState("dashboard");
  const [position, setPosition] = useState(DEFAULT_CENTER);
  const [layer, setLayer] = useState("satellite");

  const [results, setResults] = useState({
    satellite: null,
    landUse: null,
    change: null,
  });

  const pageTitles = useMemo(
    () => ({
      dashboard: "Overview",
      map: "Map Explorer",
      satellite: "Satellite Intelligence",
      change: "Change Detection",
      coordinator: "AI Coordinator",
      reports: "Reports",
    }),
    []
  );

  function navigate(page) {
    setActivePage(page);
  }

  function updateResults(newResults) {
    setResults((old) => ({
      ...old,
      ...newResults,
    }));
  }

  function renderPage() {
    switch (activePage) {
      case "map":
        return (
          <>
            <SectionHeading
              eyebrow="GEOGRAPHICAL EXPLORATION"
              title="Map explorer"
              description="Search for locations and select the geographical area for satellite analysis."
            />
            <GeoMap
              position={position}
              setPosition={setPosition}
              layer={layer}
              setLayer={setLayer}
              fullHeight
            />
          </>
        );

      case "satellite":
        return (
          <SatelliteAnalysis
            position={position}
            onSatelliteResult={(data) =>
              updateResults({ satellite: data })
            }
            onLandUseResult={(data) =>
              updateResults({ landUse: data })
            }
          />
        );

      case "change":
        return (
          <ChangeDetection
            onResult={(data) =>
              updateResults({ change: data })
            }
          />
        );

      case "coordinator":
        return (
          <CoordinatorAssistant
            onResult={updateResults}
          />
        );

      case "reports":
        return (
          <Reports
            position={position}
            layer={layer}
            results={results}
          />
        );

      default:
        return (
          <Dashboard
            position={position}
            setPosition={setPosition}
            layer={layer}
            setLayer={setLayer}
            navigate={navigate}
            results={results}
          />
        );
    }
  }

  const navigation = [
    {
      heading: "WORKSPACE",
      items: [
        { id: "dashboard", label: "Overview", icon: "▦" },
        { id: "map", label: "Map Explorer", icon: "⌖" },
      ],
    },
    {
      heading: "INTELLIGENCE",
      items: [
        { id: "satellite", label: "Satellite Intelligence", icon: "◈" },
        { id: "change", label: "Change Detection", icon: "▣" },
        { id: "coordinator", label: "AI Coordinator", icon: "✳" },
      ],
    },
    {
      heading: "MANAGEMENT",
      items: [
        { id: "reports", label: "Reports & Exports", icon: "▤" },
      ],
    },
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo">G</div>
          <div>
            <h2>GeoGuard</h2>
            <span>EARTH INTELLIGENCE</span>
          </div>
        </div>

        <div className="workspace-switcher">
          <div className="workspace-icon">EO</div>
          <div>
            <small>ACTIVE WORKSPACE</small>
            <strong>Earth observation</strong>
          </div>
          <span>⌄</span>
        </div>

        <nav className="sidebar-navigation">
          {navigation.map((group) => (
            <div className="nav-group" key={group.heading}>
              <div className="nav-heading">{group.heading}</div>

              {group.items.map((item) => (
                <button
                  key={item.id}
                  className={`nav-item ${
                    activePage === item.id ? "active" : ""
                  }`}
                  onClick={() => navigate(item.id)}
                >
                  <span className="nav-icon">{item.icon}</span>
                  <span>{item.label}</span>
                  {activePage === item.id && (
                    <span className="nav-active-dot" />
                  )}
                </button>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-orbit">◎</div>
          <strong>Observe. Understand. Respond.</strong>
          <p>Geospatial tools for environmental awareness.</p>
          <div className="sidebar-version">GEOGUARD · AI WORKSPACE</div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span>
            <span>/</span>
            <strong>{pageTitles[activePage]}</strong>
          </div>

          <div className="topbar-right">
            <div className="topbar-date">
              <small>WORKSPACE DATE</small>
              <strong>
                {new Date().toLocaleDateString(undefined, {
                  day: "2-digit",
                  month: "short",
                  year: "numeric",
                })}
              </strong>
            </div>

            <StatusBadge type="success">Local backend</StatusBadge>

            <div className="topbar-divider" />

            <div className="user-profile">
              <div className="user-avatar">GG</div>
              <div>
                <strong>GeoGuard analyst</strong>
                <small>Local session</small>
              </div>
            </div>
          </div>
        </header>

        <div className="page-content">
          {renderPage()}

          <footer className="app-footer">
            <span>GeoGuard Earth Intelligence</span>
            <span>AI-powered geospatial monitoring</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
