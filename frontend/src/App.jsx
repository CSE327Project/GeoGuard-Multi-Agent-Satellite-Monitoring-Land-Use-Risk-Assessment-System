import { useEffect, useMemo, useRef, useState } from "react";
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

// Address of the GeoGuard backend. Override it with VITE_API_URL in
// frontend/.env (see frontend/.env.example).
const API_URL = (
  import.meta.env.VITE_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

const DEFAULT_CENTER = [23.8103, 90.4125];

const MAP_LAYERS = {
  satellite: {
    name: "Satellite Imagery",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles © Esri",
    maxZoom: 19,
  },
  street: {
    name: "Street Map",
    url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution: "© OpenStreetMap contributors",
    maxZoom: 19,
  },
  terrain: {
    name: "Terrain",
    url: "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    attribution: "© OpenTopoMap contributors",
    // OpenTopoMap has no tiles beyond zoom 17 (they would show up blank).
    maxZoom: 17,
  },
};

// ==========================================
// MAP MARKER
// ==========================================

const orangeMarker = L.divIcon({
  className: "geoguard-marker",
  html: `
    <div style="
      width: 18px;
      height: 18px;
      background: #C87535;
      border: 3px solid white;
      border-radius: 50%;
      box-shadow: 0 2px 8px rgba(0,0,0,.35);
    "></div>
  `,
  iconSize: [18, 18],
  iconAnchor: [9, 9],
});

// ==========================================
// MAP CONTROLLER
// ==========================================

function MapController({ position, zoom }) {
  const map = useMap();

  useEffect(() => {
    if (position) {
      map.flyTo(position, zoom || 12, {
        duration: 1.2,
      });
    }
  }, [position, zoom, map]);

  return null;
}

// Keeps the map within the zoom range of the selected layer: the +/- buttons stop
// at the limit, and switching to a layer with a lower limit zooms out to it.
function LayerZoomLimit({ maxZoom }) {
  const map = useMap();

  useEffect(() => {
    map.setMaxZoom(maxZoom);
    if (map.getZoom() > maxZoom) {
      map.setZoom(maxZoom);
    }
  }, [map, maxZoom]);

  return null;
}

// ==========================================
// REUSABLE COMPONENTS
// ==========================================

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

function FileUpload({ title, description, onFile, accept = "image/*" }) {
  const [fileName, setFileName] = useState("");

  function handleFile(event) {
    const file = event.target.files?.[0];

    if (file) {
      setFileName(file.name);
      onFile(file);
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
    if (!file) {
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
        {file && <small>{(file.size / 1024 / 1024).toFixed(2)} MB</small>}
      </div>
      {src ? (
        <img src={src} alt={`${label} preview`} />
      ) : (
        <div className="image-preview-empty">
          <span>▧</span>
          <strong>{emptyText}</strong>
          <small>Image preview will appear here</small>
        </div>
      )}
      {file && <div className="image-preview-filename" title={file.name}>{file.name}</div>}
    </div>
  );
}

function WorkflowSteps({ steps, active = 0 }) {
  return (
    <div className="workflow-steps">
      {steps.map((step, index) => (
        <div className={`workflow-step ${index < active ? "complete" : ""} ${index === active ? "current" : ""}`} key={step}>
          <span>{index < active ? "✓" : String(index + 1).padStart(2, "0")}</span>
          <small>{step}</small>
        </div>
      ))}
    </div>
  );
}

function InfoTile({ label, value, detail, tone = "neutral" }) {
  return (
    <div className={`info-tile ${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      {detail && <small>{detail}</small>}
    </div>
  );
}

// ==========================================
// INTERACTIVE MAP
// ==========================================

function GeoMap({
  position,
  setPosition,
  layer,
  setLayer,
  fullHeight = false,
}) {
  const [search, setSearch] = useState("");
  const [searching, setSearching] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const mapRef = useRef(null);

  const currentLayer = MAP_LAYERS[layer];

  async function searchLocation(event) {
    event.preventDefault();

    if (!search.trim()) return;

    // Accept latitude, longitude directly.
    const coordinates = search.split(",").map(Number);

    if (
      coordinates.length === 2 &&
      coordinates.every(Number.isFinite) &&
      Math.abs(coordinates[0]) <= 90 &&
      Math.abs(coordinates[1]) <= 180
    ) {
      setPosition(coordinates);
      return;
    }

    setSearching(true);

    try {
      const response = await fetch(
        `${API_URL}/api/search?limit=1&q=${encodeURIComponent(search.trim())}`
      );

      // The backend always answers errors as { "error": "message" }.
      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        alert(data.error || "Unable to search for this location. Please try again.");
        return;
      }

      if (data.results?.length > 0) {
        setPosition([data.results[0].lat, data.results[0].lon]);
      } else {
        alert("Location not found. Try another search.");
      }
    } catch {
      alert(
        "Unable to reach the GeoGuard server. Make sure the backend is running and try again."
      );
    } finally {
      setSearching(false);
    }
  }

  // Downloads an image (PNG) of the area currently visible on the map, in the
  // base layer that is selected (satellite, street or terrain).
  async function downloadImage() {
    const map = mapRef.current;
    if (!map || downloading) return;

    const bounds = map.getBounds();
    const center = map.getCenter();
    const zoom = Math.round(map.getZoom());
    const clamp = (value, limit) => Math.min(limit, Math.max(-limit, value));

    const query = new URLSearchParams({
      south: clamp(bounds.getSouth(), 85).toFixed(6),
      west: clamp(bounds.getWest(), 180).toFixed(6),
      north: clamp(bounds.getNorth(), 85).toFixed(6),
      east: clamp(bounds.getEast(), 180).toFixed(6),
      zoom: String(zoom),
      layer,
    });

    setDownloading(true);

    try {
      const response = await fetch(`${API_URL}/api/imagery?${query}`);

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        alert(
          data.error ||
            "Unable to download the map image. Please try again."
        );
        return;
      }

      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");

      link.href = url;
      link.download = `GeoGuard_${layer}_${center.lat.toFixed(4)}_${center.lng.toFixed(4)}_z${zoom}.png`;

      document.body.appendChild(link);
      link.click();
      link.remove();

      URL.revokeObjectURL(url);
    } catch {
      alert(
        "Unable to reach the GeoGuard server. Make sure the backend is running and try again."
      );
    } finally {
      setDownloading(false);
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
            aria-label="Map layer"
          >
            {Object.entries(MAP_LAYERS).map(([key, item]) => (
              <option key={key} value={key}>
                {item.name}
              </option>
            ))}
          </select>
        </div>

        <div className="map-toolbar-actions">
          <button type="button" className="text-button" onClick={() => setPosition(DEFAULT_CENTER)}>Reset view</button>
          <button
            type="button"
            className="secondary-button"
            onClick={downloadImage}
            disabled={downloading}
            title="Download an image of the area shown on the map, in the selected map layer"
          >
            {downloading ? "Preparing image..." : "Download map image"}
          </button>
          <StatusBadge type="success">Map tiles available</StatusBadge>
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

      <div className="map-visual">
        <MapContainer
          ref={mapRef}
          center={position}
          zoom={12}
          scrollWheelZoom={true}
          style={{ height: "100%", width: "100%" }}
        >
          <TileLayer
            key={layer}
            attribution={currentLayer.attribution}
            url={currentLayer.url}
            maxZoom={currentLayer.maxZoom}
          />

          <LayerZoomLimit maxZoom={currentLayer.maxZoom} />

          <MapController position={position} zoom={12} />

          <Marker
            position={position}
            icon={orangeMarker}
            eventHandlers={{
              dragend: (event) => {
                setPosition([
                  event.target.getLatLng().lat,
                  event.target.getLatLng().lng,
                ]);
              },
            }}
            draggable={true}
          >
            <Popup>
              <strong>Selected monitoring location</strong>
              <br />
              GeoGuard observation point
            </Popup>
          </Marker>
        </MapContainer>

        <div className="map-legend">
          <strong>MAP KEY</strong>
          <span><i className="legend-marker" /> Selected location</span>
          <span><i className="legend-coverage" /> Imagery coverage</span>
        </div>
      </div>

      <div className="map-footer">
        <span><small>LATITUDE</small><strong>{position[0].toFixed(5)}</strong></span>
        <span><small>LONGITUDE</small><strong>{position[1].toFixed(5)}</strong></span>
        <span><small>BASE LAYER</small><strong>{currentLayer.name}</strong></span>
        <span className="map-footer-hint">Drag the marker to update the selected point</span>
      </div>
    </div>
  );
}
// ==========================================
// DASHBOARD PAGE
// ==========================================

function Dashboard({
  position,
  setPosition,
  layer,
  setLayer,
  navigate,
}) {
  return (
    <>
      <div className="welcome-banner">
        <div>
          <div className="welcome-label">GEOGUARD WORKSPACE</div>
          <h1>Earth Intelligence Center</h1>
          <p>
            Monitor satellite imagery, explore geographical areas,
            and assess environmental risks.
          </p>
          <div className="welcome-tags">
            <span>Earth observation</span>
            <span>Environmental monitoring</span>
          </div>
        </div>

        <div className="welcome-status">
          <StatusBadge type="success">Demo environment</StatusBadge>
          <span>Geospatial intelligence workspace</span>
        </div>
      </div>

      <div className="overview-stats">
        <MetricCard
          icon="⌖"
          label="Monitored areas"
          value="48"
          detail="Demo workspace figure"
          tone="orange"
        />
        <MetricCard
          icon="!"
          label="Active alerts"
          value="12"
          detail="Demo alert count"
          tone="warning"
        />
        <MetricCard
          icon="◈"
          label="Data sources"
          value="04"
          detail="Imagery providers"
          tone="teal"
        />
        <MetricCard
          icon="▤"
          label="Reports"
          value="126"
          detail="Demo report count"
          tone="blue"
        />
      </div>

      <SectionHeading
        eyebrow="MONITORING CONSOLE"
        title="Area of interest"
        description="Explore satellite imagery and select a geographical location."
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
            title="Flood overview"
            subtitle="Environmental assessment status"
            action={<StatusBadge>Demo mode</StatusBadge>}
          >
            <div className="assessment-empty">
              <div className="empty-circle">—</div>
              <div>
                <strong>Awaiting assessment</strong>
                <p>
                  Connect an analysis model to calculate flood
                  extent and impact indicators.
                </p>
              </div>
            </div>

            <div className="assessment-list">
              <div><span>Flooded area</span><strong>Not assessed</strong></div>
              <div><span>Population impact</span><strong>Not assessed</strong></div>
              <div><span>Risk classification</span><strong>Not assessed</strong></div>
            </div>

            <button
              className="primary-button full-button"
              onClick={() => navigate("flood")}
            >
              Open flood assessment →
            </button>
          </Panel>

          <Panel title="Quick actions" subtitle="Common workflows">
            <div className="quick-action" onClick={() => navigate("satellite")}>
              <span className="quick-action-icon">◈</span>
              <div>
                <strong>Analyse imagery</strong>
                <small>Upload and configure satellite data</small>
              </div>
              <span>→</span>
            </div>

            <div className="quick-action" onClick={() => navigate("change")}>
              <span className="quick-action-icon purple">▣</span>
              <div>
                <strong>Compare images</strong>
                <small>Explore before and after imagery</small>
              </div>
              <span>→</span>
            </div>

            <div className="quick-action" onClick={() => navigate("reports")}>
              <span className="quick-action-icon green">▤</span>
              <div>
                <strong>Generate report</strong>
                <small>Export a monitoring summary</small>
              </div>
              <span>→</span>
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}

// ==========================================
// SATELLITE ANALYSIS PAGE
// ==========================================

function SatelliteAnalysis() {
  const [image, setImage] = useState(null);
  const [analysisType, setAnalysisType] = useState("land-cover");
  const [resolution, setResolution] = useState("standard");
  const [message, setMessage] = useState("");
  const [submitted, setSubmitted] = useState(false);

  function startAnalysis() {
    if (!image) {
      setMessage("Please upload a satellite image first.");
      setSubmitted(false);
      return;
    }
    setSubmitted(true);
    setMessage("Your input is ready. Connect the GeoGuard analysis API to run the selected model and return real results.");
  }

  return (
    <>
      <SectionHeading
        eyebrow="IMAGERY INTELLIGENCE / PROCESSING WORKSPACE"
        title="Satellite analysis"
        description="Prepare imagery, select an analysis objective, and review the processing requirements before running a model."
        action={<StatusBadge type="warning">Model integration required</StatusBadge>}
      />
      <WorkflowSteps steps={["Upload imagery", "Configure analysis", "Run model", "Review output"]} active={image ? 1 : 0} />

      <div className="analysis-layout">
        <div className="analysis-main-column">
          <Panel title="01 · Input imagery" subtitle="Upload a satellite image for the selected workflow">
            <FileUpload
              title="Drop satellite imagery here"
              description="Choose a JPG, JPEG, or PNG image from your computer."
              onFile={(file) => { setImage(file); setMessage(""); setSubmitted(false); }}
            />
            {image && (
              <div className="selected-file-row">
                <span className="selected-file-icon">▧</span>
                <div><strong>{image.name}</strong><small>{(image.size / 1024 / 1024).toFixed(2)} MB · Image selected</small></div>
                <StatusBadge type="success">Ready</StatusBadge>
              </div>
            )}
            <div className="input-guidance"><strong>Input guidance</strong><span>Use clear, georeferenced imagery where possible. The actual model may require specific bands, dimensions, or file formats.</span></div>
          </Panel>

          <Panel title="02 · Analysis configuration" subtitle="Choose the task that best matches your monitoring objective">
            <div className="analysis-type-grid">
              {[
                { id: "land-cover", icon: "▦", title: "Land cover", text: "Classify land surface types" },
                { id: "water", icon: "≈", title: "Water bodies", text: "Identify rivers, lakes, and water" },
                { id: "vegetation", icon: "❋", title: "Vegetation", text: "Inspect vegetation coverage" },
                { id: "flood", icon: "⌁", title: "Flood extent", text: "Prepare flood-area mapping" },
              ].map((item) => (
                <button type="button" key={item.id} className={`analysis-type-card ${analysisType === item.id ? "selected" : ""}`} onClick={() => { setAnalysisType(item.id); setSubmitted(false); }}>
                  <span>{item.icon}</span><strong>{item.title}</strong><small>{item.text}</small>
                </button>
              ))}
            </div>
            <div className="form-grid-two">
              <label className="form-field"><span>Processing profile</span><select className="form-control" value={resolution} onChange={(e) => setResolution(e.target.value)}><option value="standard">Standard review</option><option value="high">High-detail review</option><option value="fast">Fast preview (if supported)</option></select></label>
              <label className="form-field"><span>Output preference</span><select className="form-control" defaultValue="map"><option value="map">Map and summary</option><option value="mask">Classification mask</option><option value="both">Both outputs</option></select></label>
            </div>
            <div className="configuration-note"><strong>Before processing</strong><p>Confirm that the selected image matches the input requirements of your connected model. This screen currently prepares the request; it does not perform remote sensing inference by itself.</p></div>
            <button className="primary-button full-button" onClick={startAnalysis}>Prepare analysis request <span>→</span></button>
            {message && <p className={`notice-message ${submitted ? "notice-info" : ""}`}>{message}</p>}
          </Panel>
        </div>

        <aside className="analysis-side-column">
          <Panel title="Input preview" subtitle="Local image preview">
            <ImagePreview file={image} label="Satellite image" emptyText="Waiting for imagery" />
          </Panel>
          <Panel title="Workflow status" subtitle="Current request readiness">
            <div className="status-list">
              <div><span>Image selected</span><StatusBadge type={image ? "success" : "warning"}>{image ? "Ready" : "Pending"}</StatusBadge></div>
              <div><span>Analysis type</span><strong>{analysisType.replace("-", " ")}</strong></div>
              <div><span>Processing profile</span><strong>{resolution === "high" ? "High detail" : resolution === "standard" ? "Standard" : "Fast preview"}</strong></div>
              <div><span>Model service</span><StatusBadge type="warning">Not connected</StatusBadge></div>
            </div>
          </Panel>
          <div className="help-card"><span>i</span><div><strong>What happens next?</strong><p>When the backend is connected, this page can send the image and configuration to the model, then display its map, metrics, and downloadable outputs.</p></div></div>
        </aside>
      </div>

      <Panel title="03 · Analysis output" subtitle="Model results will be displayed here after backend integration">
        <div className="results-placeholder"><div className="results-placeholder-icon">◈</div><div><strong>{submitted ? "Request prepared — awaiting model response" : "No analysis has been run"}</strong><p>{submitted ? "The frontend has validated that an image is selected. No classification or measurement has been generated." : "Upload an image and configure the analysis to prepare a request. Actual land-cover classes, masks, and measurements require a connected model."}</p></div><StatusBadge type="warning">No inference yet</StatusBadge></div>
      </Panel>
    </>
  );
}
// ==========================================
// FLOOD ASSESSMENT PAGE
// ==========================================

function FloodAssessment() {
  const [image, setImage] = useState(null);
  const [region, setRegion] = useState("Dhaka");
  const [eventDate, setEventDate] = useState("");
  const [scenario, setScenario] = useState("inundation");
  const [message, setMessage] = useState("");
  const [prepared, setPrepared] = useState(false);

  function assessFlood() {
    if (!image) {
      setMessage("Upload a satellite image before preparing the assessment.");
      setPrepared(false);
      return;
    }

    if (!region.trim()) {
      setMessage("Enter the affected region name.");
      setPrepared(false);
      return;
    }

    setPrepared(true);
    setMessage(
      "Assessment inputs are ready. A flood-detection model and supporting geospatial data are required to calculate real flood extent and impact."
    );
  }

  return (
    <>
      <SectionHeading
        eyebrow="DISASTER INTELLIGENCE / HYDROLOGICAL MONITORING"
        title="Flood assessment"
        description="Prepare a flood-monitoring case with imagery, event details, and an area of interest."
        action={<StatusBadge type="warning">Awaiting model</StatusBadge>}
      />

      <div className="flood-intro-strip">
        <div className="flood-intro-icon">≈</div>
        <div>
          <strong>Flood monitoring workspace</strong>
          <p>
            Use this workflow to organise an event assessment. Flood extent,
            depth, severity, and population impact are not calculated until a
            validated model and required datasets are connected.
          </p>
        </div>
      </div>

      <div className="analysis-layout">
        <div className="analysis-main-column">
          <Panel
            title="Assessment setup"
            subtitle="Define the event and provide satellite imagery"
          >
            <WorkflowSteps
              steps={[
                "Define event",
                "Add imagery",
                "Prepare assessment",
                "View results",
              ]}
              active={prepared ? 2 : image ? 1 : 0}
            />

            <div className="form-grid-two">
              <label className="form-field">
                <span>Area / region name</span>
                <input
                  className="form-control"
                  value={region}
                  onChange={(e) => {
                    setRegion(e.target.value);
                    setPrepared(false);
                  }}
                  placeholder="e.g. Dhaka, Bangladesh"
                />
              </label>

              <label className="form-field">
                <span>Event observation date</span>
                <input
                  className="form-control"
                  type="date"
                  value={eventDate}
                  onChange={(e) => {
                    setEventDate(e.target.value);
                    setPrepared(false);
                  }}
                />
              </label>
            </div>

            <label className="form-field">
              <span>Assessment focus</span>
              <select
                className="form-control"
                value={scenario}
                onChange={(e) => setScenario(e.target.value)}
              >
                <option value="inundation">Flooded-area delineation</option>
                <option value="exposure">Exposure screening</option>
                <option value="change">Before / after water change</option>
              </select>
            </label>

            <div className="upload-section-label">
              <strong>Satellite input</strong>
              <small>Upload a scene covering the selected region</small>
            </div>

            <FileUpload
              title="Upload flood-monitoring imagery"
              description="JPG, JPEG, or PNG image"
              onFile={(file) => {
                setImage(file);
                setMessage("");
                setPrepared(false);
              }}
            />

            {image && (
              <div className="selected-file-row">
                <span className="selected-file-icon">▧</span>
                <div>
                  <strong>{image.name}</strong>
                  <small>
                    {(image.size / 1024 / 1024).toFixed(2)} MB · Selected input
                  </small>
                </div>
                <StatusBadge type="success">Added</StatusBadge>
              </div>
            )}

            <button
              className="primary-button full-button"
              onClick={assessFlood}
            >
              Prepare flood assessment <span>→</span>
            </button>

            {message && (
              <p className={`notice-message ${prepared ? "notice-info" : ""}`}>
                {message}
              </p>
            )}
          </Panel>

          <Panel
            title="Assessment output"
            subtitle="Expected indicators once the flood model is connected"
          >
            <div className="info-tile-grid three">
              <InfoTile
                label="Flood extent"
                value="— km²"
                detail="Not calculated"
              />
              <InfoTile
                label="Affected assets"
                value="—"
                detail="Not calculated"
              />
              <InfoTile
                label="Risk level"
                value="Pending"
                detail="No model output"
                tone="warning"
              />
            </div>

            <div className="results-placeholder compact">
              <div className="results-placeholder-icon">⌁</div>
              <div>
                <strong>
                  {prepared
                    ? "Assessment prepared"
                    : "No flood assessment available"}
                </strong>
                <p>
                  {prepared
                    ? `Inputs for ${region} have been prepared. The system has not generated a flood map or risk score.`
                    : "After model integration, this area can show a flood mask, affected-area statistics, and a risk summary."}
                </p>
              </div>
            </div>
          </Panel>
        </div>

        <aside className="analysis-side-column">
          <Panel title="Imagery preview" subtitle="Uploaded source image">
            <ImagePreview
              file={image}
              label="Flood input"
              emptyText="No flood image yet"
            />
          </Panel>

          <Panel
            title="Readiness checklist"
            subtitle="Inputs required for a reliable assessment"
          >
            <div className="checklist-list">
              <div className={region.trim() ? "checked" : ""}>
                <span>{region.trim() ? "✓" : "1"}</span>
                <div>
                  <strong>Area identified</strong>
                  <small>{region.trim() ? region : "Enter a region"}</small>
                </div>
              </div>

              <div className={image ? "checked" : ""}>
                <span>{image ? "✓" : "2"}</span>
                <div>
                  <strong>Satellite imagery</strong>
                  <small>{image ? "Image selected" : "Upload an image"}</small>
                </div>
              </div>

              <div className={eventDate ? "checked" : ""}>
                <span>{eventDate ? "✓" : "3"}</span>
                <div>
                  <strong>Event date</strong>
                  <small>{eventDate || "Optional event date"}</small>
                </div>
              </div>

              <div>
                <span>4</span>
                <div>
                  <strong>Flood model</strong>
                  <small>Backend integration required</small>
                </div>
              </div>
            </div>
          </Panel>

          <div className="help-card">
            <span>!</span>
            <div>
              <strong>Interpret results carefully</strong>
              <p>
                Satellite-based flood mapping can be affected by clouds,
                image timing, resolution, and built-up surfaces. Do not use
                placeholder values as emergency guidance.
              </p>
            </div>
          </div>
        </aside>
      </div>
    </>
  );
}

// ==========================================
// CHANGE DETECTION PAGE
// ==========================================

const ALIGNMENT_TEXT = {
  good: "Good",
  fair: "Fair",
  poor: "Poor",
  unknown: "Unknown",
};

function ChangeOverlayView({ afterUrl, overlay, showChanges }) {
  return (
    <div className="change-overlay-stage">
      <div className="change-overlay-view">
        <img src={afterUrl} alt="Later scene" />
        {showChanges && (
          <img
            className="change-overlay-layer"
            src={overlay}
            alt="Detected changes highlighted in red"
          />
        )}
      </div>
    </div>
  );
}

function ChangeDetection() {
  const [before, setBefore] = useState(null);
  const [after, setAfter] = useState(null);
  const [afterUrl, setAfterUrl] = useState("");
  const [beforeDate, setBeforeDate] = useState("");
  const [afterDate, setAfterDate] = useState("");
  const [sensitivity, setSensitivity] = useState("medium");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [showChanges, setShowChanges] = useState(true);
  const [split, setSplit] = useState(50);
  const afterUrlRef = useRef("");

  // Free the browser's copy of the later image when leaving the page.
  useEffect(
    () => () => {
      if (afterUrlRef.current) URL.revokeObjectURL(afterUrlRef.current);
    },
    []
  );

  function clearResult() {
    setResult(null);
    setMessage("");
  }

  function chooseAfter(file) {
    if (afterUrlRef.current) URL.revokeObjectURL(afterUrlRef.current);
    afterUrlRef.current = URL.createObjectURL(file);
    setAfterUrl(afterUrlRef.current);
    setAfter(file);
    clearResult();
  }

  async function compareImages() {
    if (loading) return;

    if (!before || !after) {
      setMessage(
        "Upload both the earlier and later images before comparing."
      );
      setResult(null);
      return;
    }

    if (
      beforeDate &&
      afterDate &&
      new Date(afterDate) < new Date(beforeDate)
    ) {
      setMessage(
        "The after-image date must be later than or equal to the before-image date."
      );
      setResult(null);
      return;
    }

    const form = new FormData();
    form.append("before", before);
    form.append("after", after);
    if (beforeDate) form.append("before_date", beforeDate);
    if (afterDate) form.append("after_date", afterDate);
    form.append("sensitivity", sensitivity);

    setLoading(true);
    setMessage("");
    setResult(null);

    try {
      const response = await fetch(`${API_URL}/api/change-detection`, {
        method: "POST",
        body: form,
      });

      // The backend always answers errors as { "error": "message" }.
      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        setMessage(
          data.error || "Unable to compare the images. Please try again."
        );
        return;
      }

      setResult(data);
    } catch {
      setMessage(
        "Unable to reach the GeoGuard server. Make sure the backend is running and try again."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <SectionHeading
        eyebrow="TEMPORAL ANALYSIS / LAND-SURFACE CHANGE"
        title="Change detection"
        description="Compare two satellite scenes of the same area and highlight where they differ."
        action={<StatusBadge type="success">Pixel comparison (no ML)</StatusBadge>}
      />

      <WorkflowSteps
        steps={[
          "Earlier scene",
          "Later scene",
          "Compare inputs",
          "Inspect change map",
        ]}
        active={result ? 3 : loading ? 2 : before || after ? 1 : 0}
      />

      <div className="change-upload-grid">
        <Panel
          title="01 · Earlier image"
          subtitle="Baseline / before observation"
        >
          <FileUpload
            title="Upload earlier image"
            description="Select the baseline satellite scene."
            onFile={(file) => {
              setBefore(file);
              clearResult();
            }}
          />

          <label className="form-field date-field">
            <span>Observation date</span>
            <input
              className="form-control"
              type="date"
              value={beforeDate}
              onChange={(e) => {
                setBeforeDate(e.target.value);
                clearResult();
              }}
            />
          </label>

          <ImagePreview
            file={before}
            label="Before scene"
            emptyText="Earlier scene preview"
          />
        </Panel>

        <Panel
          title="02 · Later image"
          subtitle="Recent / after observation"
        >
          <FileUpload
            title="Upload later image"
            description="Select the later satellite scene."
            onFile={chooseAfter}
          />

          <label className="form-field date-field">
            <span>Observation date</span>
            <input
              className="form-control"
              type="date"
              value={afterDate}
              onChange={(e) => {
                setAfterDate(e.target.value);
                clearResult();
              }}
            />
          </label>

          <ImagePreview
            file={after}
            label="After scene"
            emptyText="Later scene preview"
          />
        </Panel>
      </div>

      <Panel
        title="03 · Comparison workspace"
        subtitle="Check the two inputs, then run the comparison"
      >
        <div className="comparison-summary-row">
          <div>
            <small>BEFORE</small>
            <strong>{before ? before.name : "No image selected"}</strong>
            <span>{beforeDate || "Date not specified"}</span>
          </div>

          <div className="comparison-arrow">→</div>

          <div>
            <small>AFTER</small>
            <strong>{after ? after.name : "No image selected"}</strong>
            <span>{afterDate || "Date not specified"}</span>
          </div>
        </div>

        {before && after && (
          <div className="comparison-slider-area">
            <div className="comparison-slider-labels">
              <span>Earlier image</span>
              <span>Later image</span>
            </div>

            <input
              aria-label="Comparison divider position"
              type="range"
              min="0"
              max="100"
              value={split}
              onChange={(e) => setSplit(Number(e.target.value))}
            />

            <div className="comparison-slider-caption">
              Divider position: {split}% · Visual input review only; the
              computed change map appears in the results below.
            </div>
          </div>
        )}

        <label className="form-field date-field">
          <span>Sensitivity</span>
          <select
            className="form-control"
            value={sensitivity}
            onChange={(e) => {
              setSensitivity(e.target.value);
              clearResult();
            }}
          >
            <option value="low">Low – only strong changes</option>
            <option value="medium">Medium</option>
            <option value="high">High – include subtle changes</option>
          </select>
        </label>

        <button
          className="primary-button"
          onClick={compareImages}
          disabled={loading}
        >
          {loading ? "Comparing images..." : "Compare images"}{" "}
          {!loading && <span>→</span>}
        </button>

        {message && <p className="notice-message">{message}</p>}
      </Panel>

      <Panel
        title="04 · Change-analysis results"
        subtitle={
          result
            ? "Pixel-by-pixel comparison of the two scenes"
            : "Compare the two scenes to see where they differ"
        }
      >
        <div className="info-tile-grid three">
          <InfoTile
            label="Changed area"
            value={result ? `${result.changed_percent.toFixed(1)}%` : "— %"}
            detail={
              result
                ? `${result.change_level_label} · share of the scene`
                : "Not compared yet"
            }
          />
          <InfoTile
            label="Change classes"
            value="—"
            detail="Needs the ML model"
          />
          <InfoTile
            label="Scene alignment"
            value={result ? ALIGNMENT_TEXT[result.alignment.label] : "Pending"}
            detail={
              result
                ? result.alignment.score == null
                  ? "Could not be measured"
                  : `Similarity ${result.alignment.score.toFixed(2)}`
                : "Not processed"
            }
            tone={
              !result || result.alignment.label === "poor"
                ? "warning"
                : "neutral"
            }
          />
        </div>

        {result ? (
          <>
            <div className="change-result-toolbar">
              <label className="change-toggle">
                <input
                  type="checkbox"
                  checked={showChanges}
                  onChange={(e) => setShowChanges(e.target.checked)}
                />
                Highlight changes in red
              </label>
              <small>
                {result.changed_pixels.toLocaleString()} of{" "}
                {result.total_pixels.toLocaleString()} pixels differ · compared
                at {result.working_size.width} × {result.working_size.height}
                {result.days_between != null &&
                  ` · ${result.days_between} days apart`}
              </small>
            </div>

            <ChangeOverlayView
              afterUrl={afterUrl}
              overlay={result.overlay}
              showChanges={showChanges}
            />

            {result.warnings.map((warning) => (
              <p className="notice-message" key={warning}>
                {warning}
              </p>
            ))}

            <p className="change-disclaimer">{result.disclaimer}</p>
          </>
        ) : (
          <div className="results-placeholder compact">
            <div className="results-placeholder-icon">▣</div>
            <div>
              <strong>
                {loading
                  ? "Comparing the images…"
                  : before && after
                    ? "Ready to compare"
                    : "Waiting for two input scenes"}
              </strong>
              <p>
                {loading
                  ? "Aligning the scenes and measuring the differences."
                  : "Upload both scenes and press Compare images. GeoGuard compares them pixel by pixel and highlights where they differ. Land-cover change classes need the ML model."}
              </p>
            </div>
          </div>
        )}
      </Panel>
    </>
  );
}

// ==========================================
// REPORTS PAGE
// ==========================================

function Reports({ position, layer }) {
  const [reportTitle, setReportTitle] = useState(
    "GeoGuard Monitoring Report"
  );
  const [includeMap, setIncludeMap] = useState(true);
  const [includeWorkflow, setIncludeWorkflow] = useState(true);
  const [includeLimitations, setIncludeLimitations] = useState(true);
  const [downloaded, setDownloaded] = useState(false);

  function buildReport() {
    const sections = [];

    if (includeMap) {
      sections.push(
        `MAP INFORMATION\nLatitude: ${position[0].toFixed(6)}\nLongitude: ${position[1].toFixed(6)}\nSelected map layer: ${MAP_LAYERS[layer].name}`
      );
    }

    if (includeWorkflow) {
      sections.push(
        "WORKFLOW STATUS\nFlood assessment: Not processed\nSatellite analysis: Not processed\nChange detection: Not processed"
      );
    }

    if (includeLimitations) {
      sections.push(
        "DATA AND MODEL LIMITATIONS\nThis frontend report does not contain AI-generated predictions or verified environmental measurements. Real analysis requires connected GeoGuard backend services and validated input data."
      );
    }

    return `GEOGUARD | EARTH INTELLIGENCE
${reportTitle}
Generated: ${new Date().toLocaleString()}
Environment: Demonstration frontend

${sections.join("\n\n")}

END OF REPORT`;
  }

  function downloadReport() {
    const blob = new Blob([buildReport()], {
      type: "text/plain;charset=utf-8",
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = "GeoGuard_Monitoring_Report.txt";

    document.body.appendChild(link);
    link.click();
    link.remove();

    URL.revokeObjectURL(url);
    setDownloaded(true);
  }

  return (
    <>
      <SectionHeading
        eyebrow="MANAGEMENT / DOCUMENT CENTER"
        title="Reports & exports"
        description="Build a monitoring summary using the current workspace information and clearly identified processing status."
        action={<StatusBadge type="success">Export available</StatusBadge>}
      />

      <div className="reports-layout">
        <div className="reports-main-column">
          <Panel
            title="Report configuration"
            subtitle="Choose the information to include in your export"
          >
            <label className="form-field">
              <span>Report title</span>
              <input
                className="form-control"
                value={reportTitle}
                onChange={(e) => {
                  setReportTitle(e.target.value);
                  setDownloaded(false);
                }}
              />
            </label>

            <div className="report-options">
              <label>
                <input
                  type="checkbox"
                  checked={includeMap}
                  onChange={(e) => setIncludeMap(e.target.checked)}
                />
                <span>
                  <strong>Map information</strong>
                  <small>Coordinates and selected basemap</small>
                </span>
              </label>

              <label>
                <input
                  type="checkbox"
                  checked={includeWorkflow}
                  onChange={(e) => setIncludeWorkflow(e.target.checked)}
                />
                <span>
                  <strong>Workflow status</strong>
                  <small>Satellite, flood, and change-detection status</small>
                </span>
              </label>

              <label>
                <input
                  type="checkbox"
                  checked={includeLimitations}
                  onChange={(e) => setIncludeLimitations(e.target.checked)}
                />
                <span>
                  <strong>Data and model limitations</strong>
                  <small>Clarifies which outputs have not been generated</small>
                </span>
              </label>
            </div>

            <div className="report-action-row">
              <button className="primary-button" onClick={downloadReport}>
                Download text report <span>↓</span>
              </button>

              <button
                className="secondary-button"
                onClick={() => window.print()}
              >
                Print / Save as PDF
              </button>
            </div>

            {downloaded && (
              <p className="notice-message notice-info">
                Your text report has been generated.
              </p>
            )}
          </Panel>

          <Panel
            title="Report preview"
            subtitle="Preview of the report content before export"
          >
            <pre className="report-preview">{buildReport()}</pre>
          </Panel>
        </div>

        <aside className="reports-side-column">
          <Panel title="Workspace snapshot" subtitle="Current map context">
            <div className="report-snapshot">
              <div className="snapshot-icon">⌖</div>
              <div>
                <small>SELECTED LOCATION</small>
                <strong>
                  {position[0].toFixed(4)}, {position[1].toFixed(4)}
                </strong>
              </div>
            </div>

            <div className="status-list">
              <div>
                <span>Basemap</span>
                <strong>{MAP_LAYERS[layer].name}</strong>
              </div>
              <div>
                <span>Flood model</span>
                <StatusBadge type="warning">Not connected</StatusBadge>
              </div>
              <div>
                <span>Satellite model</span>
                <StatusBadge type="warning">Not connected</StatusBadge>
              </div>
              <div>
                <span>Change model</span>
                <StatusBadge type="warning">Not connected</StatusBadge>
              </div>
            </div>
          </Panel>

          <div className="help-card">
            <span>✓</span>
            <div>
              <strong>Transparent reporting</strong>
              <p>
                Exports clearly label the current demo state and avoid
                presenting placeholder metrics as measured results.
              </p>
            </div>
          </div>
        </aside>
      </div>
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

  const pageTitles = useMemo(
    () => ({
      dashboard: "Overview",
      map: "Map Explorer",
      satellite: "Satellite Analysis",
      flood: "Flood Assessment",
      change: "Change Detection",
      reports: "Reports",
    }),
    []
  );

  function navigate(page) {
    setActivePage(page);
  }

  function renderPage() {
    switch (activePage) {
      case "map":
        return (
          <>
            <SectionHeading
              eyebrow="GEOGRAPHICAL EXPLORATION"
              title="Map explorer"
              description="Search by place name or coordinates, switch basemaps, and reposition the monitoring point."
              action={<StatusBadge type="success">Interactive map</StatusBadge>}
            />

            <div className="map-explorer-info">
              <div>
                <span>⌖</span>
                <strong>Location search</strong>
                <small>Search a place or paste latitude / longitude</small>
              </div>

              <div>
                <span>◈</span>
                <strong>Layer controls</strong>
                <small>Switch between satellite, street, and terrain</small>
              </div>

              <div>
                <span>↗</span>
                <strong>Movable marker</strong>
                <small>Drag the marker to update coordinates</small>
              </div>
            </div>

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
        return <SatelliteAnalysis />;

      case "flood":
        return <FloodAssessment />;

      case "change":
        return <ChangeDetection />;

      case "reports":
        return <Reports position={position} layer={layer} />;

      default:
        return (
          <Dashboard
            position={position}
            setPosition={setPosition}
            layer={layer}
            setLayer={setLayer}
            navigate={navigate}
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
        { id: "satellite", label: "Satellite Analysis", icon: "◈" },
        { id: "flood", label: "Flood Assessment", icon: "≈" },
        { id: "change", label: "Change Detection", icon: "▣" },
      ],
    },
    {
      heading: "MANAGEMENT",
      items: [
        { id: "reports", label: "Reports", icon: "▤" },
      ],
    },
  ];

  return (
    <div className="app-shell">
      {/* SIDEBAR */}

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
          <div className="sidebar-version">GEOGUARD · DEMO VERSION</div>
        </div>
      </aside>

      {/* MAIN CONTENT */}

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

            <StatusBadge type="success">Demo environment</StatusBadge>

            <div className="topbar-divider" />

            <div className="user-profile">
              <div className="user-avatar">GG</div>
              <div>
                <strong>GeoGuard analyst</strong>
                <small>Local session</small>
              </div>
              <span>⌄</span>
            </div>
          </div>
        </header>

        <div className="page-content">
          {renderPage()}

          <footer className="app-footer">
            <span>GeoGuard Earth Intelligence</span>
            <span>
              Demonstration environment · {new Date().getFullYear()}
            </span>
          </footer>
        </div>
      </main>
    </div>
  );
}