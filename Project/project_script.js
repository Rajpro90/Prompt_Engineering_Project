// Global datastore holding points fetched from backend
let cityAQIData = [];

// Base API URL for FastAPI backend
const API_BASE = "http://localhost:8000/api";

// Helper to determine color from AQI
function getAQIColorHex(aqi) {
    if (aqi <= 50) return '#22C55E'; // Green
    if (aqi <= 100) return '#FACC15'; // Yellow
    if (aqi <= 150) return '#F97316'; // Orange
    if (aqi <= 200) return '#EF4444'; // Red
    return '#8B5CF6'; // Purple (Haz)
}

function getAQICategory(aqi) {
    if (aqi <= 50) return 'Good Air Quality';
    if (aqi <= 100) return 'Moderate Air Quality';
    if (aqi <= 150) return 'Unhealthy for Sensitive Groups';
    if (aqi <= 200) return 'Unhealthy Air Quality';
    return 'Hazardous Air Quality';
}

let world;

document.addEventListener("DOMContentLoaded", async () => {
    initDateTime();
    setupControls();
    
    try {
        // Fetch Live Map nodes from FastAPI
        const res = await fetch(`${API_BASE}/map/global-aqi`);
        if(res.ok) {
            cityAQIData = await res.json();
        }
        
        // Fetch specific current AQI metrics
        const aqiRes = await fetch(`${API_BASE}/aqi/current`);
        if(aqiRes.ok) {
            const currentAqi = await aqiRes.json();
            updateLeftPanel(currentAqi); 
        }
    } catch (err) {
        console.error("Backend offline or CORS failed:", err);
    }

    initGlobe();
});

function initDateTime() {
    const el = document.getElementById('current-datetime');
    if (!el) return;
    setInterval(() => {
        const now = new Date();
        const d = now.toLocaleDateString('en-GB');
        const t = now.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
        el.innerText = `${d} ${t}`;
    }, 1000);
}

function updateLeftPanel(data) {
    if(!data) return;
    
    document.getElementById('main-aqi').innerText = data.aqi;
    document.getElementById('main-pollutant').innerText = data.dominant_pollutant;
    document.getElementById('main-aqi').style.color = getAQIColorHex(data.aqi);
    
    const catEl = document.getElementById('main-category');
    if (catEl) {
        catEl.innerText = data.category;
        catEl.style.color = getAQIColorHex(data.aqi);
    }
    
    // Hydrate current location specifically returned from the Geopy cache
    const locEl = document.getElementById('current-loc');
    if (locEl && data.location) locEl.innerText = data.location;
}

function initGlobe() {
    const container = document.getElementById('globeViz');
    if(!container) return;

    // We use Globe object from globe.gl CDN script
    world = Globe()
        (container)
        .globeImageUrl('https://unpkg.com/three-globe/example/img/earth-blue-marble.jpg')
        .bumpImageUrl('https://unpkg.com/three-globe/example/img/earth-topology.png')
        .backgroundImageUrl('https://unpkg.com/three-globe/example/img/night-sky.png')
        .showAtmosphere(true)
        .atmosphereColor('#3B82F6')
        .atmosphereAltitude(0.25)
        
        // HTML Elements for Markers
        .htmlElementsData(cityAQIData)
        .htmlElement(d => {
            const el = document.createElement('div');
            el.className = 'marker-container';
            
            const pulse = document.createElement('div');
            pulse.className = 'marker-pulse';
            pulse.innerText = d.aqi;
            pulse.style.backgroundColor = getAQIColorHex(d.aqi);
            pulse.style.color = d.aqi > 100 && d.aqi <= 150 ? '#000' : '#FFF'; // contrast fix for yellow/orange
            
            el.appendChild(pulse);
            
            // Interaction logic
            el.onmouseenter = () => {
                world.controls().autoRotate = false;
                pulse.style.transform = 'scale(1.2)';
                pulse.style.zIndex = 1000;
                // We can't easily rely on Globe's default tooltip for HTML elements smoothly
            };
            el.onmouseleave = () => {
                world.controls().autoRotate = true;
                pulse.style.transform = 'scale(1)';
                pulse.style.zIndex = 'auto';
            };
            return el;
        })
        .htmlAltitude(0.01) // Hover slightly above globe surface
        
        // Polygons/Points backup or tooltips
        .labelsData(cityAQIData)
        .labelLat(d => d.lat)
        .labelLng(d => d.lng)
        .labelText(d => '') // hide default text, let HTML marker show AQI
        .labelSize(0)
        .labelDotRadius(0.5)
        .labelColor(() => 'rgba(255,255,255,0)')
        .labelResolution(2)
        // Custom Tooltip HTML
        .labelLabel(d => {
            const color = getAQIColorHex(d.aqi);
            const contrast = d.aqi > 50 && d.aqi <= 100 ? '#000' : '#FFF';
            return `
                <div class="glass-tooltip">
                    <div class="tt-header">
                        <span>Details</span>
                        <strong>${d.city}, ${d.country}</strong>
                    </div>
                    <div class="tt-main">
                        <div class="tt-aqi-box" style="background:${color}; color:${contrast}">
                            ${d.aqi}<small>AQI</small>
                        </div>
                        <div class="tt-desc">
                            ${d.desc}
                        </div>
                    </div>
                    <div class="tt-footer">
                        <span>🌡️ ${d.pol}</span>
                        <span>💧 ${d.hum}</span>
                        <span>💨 ${d.wind}</span>
                    </div>
                </div>
            `;
        });

    // Initial position
    world.pointOfView({ lat: 20, lng: 80, altitude: 2.5 });

    // Auto-rotate setup
    world.controls().autoRotate = true;
    world.controls().autoRotateSpeed = 0.5;
    world.controls().enableDamping = true;
    
    // Update coordinates smoothly
    world.controls().addEventListener('change', () => {
        const pov = world.pointOfView();
        document.getElementById('coord-x').innerText = pov.lat.toFixed(6);
        document.getElementById('coord-y').innerText = pov.lng.toFixed(6);
    });
    
    // Resize handler
    window.addEventListener('resize', () => {
        world.width(window.innerWidth).height(window.innerHeight);
    });
}

function setupControls() {
    // Zoom In/Out
    document.getElementById('zoom-in').addEventListener('click', () => {
        const currentAlti = world.pointOfView().altitude;
        world.pointOfView({ altitude: Math.max(0.5, currentAlti - 0.5) }, 500);
    });
    document.getElementById('zoom-out').addEventListener('click', () => {
        const currentAlti = world.pointOfView().altitude;
        world.pointOfView({ altitude: Math.min(5, currentAlti + 0.5) }, 500);
    });

    // 3D vs Map Toggles (Visual only for mockup)
    const btn3d = document.getElementById('btn-3d');
    const btnMap = document.getElementById('btn-map');

    btnMap.addEventListener('click', () => {
        btn3d.classList.remove('active');
        btnMap.classList.add('active');
        // If integrating a real 2D map, we would hide the Globe canvas and show Leaflet here.
        alert('Switching to 2D Map View (Placeholder)');
    });

    btn3d.addEventListener('click', () => {
        btnMap.classList.remove('active');
        btn3d.classList.add('active');
    });
}

// --- Liquid Glass Details Modal ---
let modalTrendChart, modalBreakdownChart;

function openDetailsModal() {
    document.getElementById('details-modal').classList.add('active');
    
    // Animate Gauge Needle
    setTimeout(() => {
        let aqiVis = 137; // Mock AQI for details
        let angle = -90 + (Math.min(aqiVis, 300) / 300) * 180;
        const needle = document.getElementById('modal-gauge-needle');
        if (needle) needle.style.transform = `translateX(-50%) rotate(${angle}deg)`;
        
        // Animate Source Bars
        const sourceBars = document.querySelectorAll('.source-bar-fill');
        const targetWidths = ['45%', '30%', '15%', '10%'];
        sourceBars.forEach((bar, idx) => {
            bar.style.width = targetWidths[idx];
        });
    }, 150);

    // Initialize/Update Charts
    initModalCharts();
}

function closeDetailsModal() {
    document.getElementById('details-modal').classList.remove('active');
    const needle = document.getElementById('modal-gauge-needle');
    if (needle) needle.style.transform = `translateX(-50%) rotate(-90deg)`; // reset
    
    // Reset Source Bars
    const sourceBars = document.querySelectorAll('.source-bar-fill');
    sourceBars.forEach(bar => bar.style.width = '0%');
}

function initModalCharts() {
    if (typeof Chart === 'undefined') return;
    
    Chart.defaults.color = '#9CA3AF';
    Chart.defaults.font.family = 'Inter';

    // Trend Chart
    const ctxTrend = document.getElementById('modalTrendChart').getContext('2d');
    if (modalTrendChart) modalTrendChart.destroy();
    
    // Create gradient
    let grad = ctxTrend.createLinearGradient(0, 0, 0, 160);
    grad.addColorStop(0, `rgba(249, 115, 22, 0.4)`);
    grad.addColorStop(1, `rgba(249, 115, 22, 0.0)`);

    modalTrendChart = new Chart(ctxTrend, {
        type: 'line',
        data: {
            labels: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            datasets: [{
                label: 'AQI forecast',
                data: [149, 162, 155, 140, 130, 125, 120],
                borderColor: '#F97316',
                backgroundColor: grad,
                fill: true,
                tension: 0.4,
                pointRadius: 4,
                pointBackgroundColor: '#111827',
                pointBorderColor: '#F97316',
                pointBorderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: { backgroundColor: 'rgba(17, 24, 39, 0.9)', titleColor: '#FFF', bodyColor: '#FFF' },
                // Disable datalabels for trend chart if globally registered
                datalabels: { display: false }
            },
            interaction: { mode: 'index', intersect: false },
            scales: {
                x: { grid: { display: false } },
                y: { grid: { color: 'rgba(255,255,255,0.05)' }, beginAtZero: true }
            }
        }
    });

    // Breakdown Chart
    const ctxBreakdown = document.getElementById('modalBreakdownChart').getContext('2d');
    if (modalBreakdownChart) modalBreakdownChart.destroy();

    modalBreakdownChart = new Chart(ctxBreakdown, {
        type: 'bar',
        data: {
            labels: ['PM2.5', 'PM10', 'NO2', 'CO'],
            datasets: [{
                data: [54, 102, 22, 1], // values based on prompt
                backgroundColor: ['#EF4444', '#F59E0B', '#22C55E', '#22C55E'],
                borderRadius: 4
            }]
        },
        options: {
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                datalabels: {
                    color: '#F9FAFB',
                    anchor: 'end',
                    align: 'end',
                    font: { weight: 'bold', family: 'Inter' },
                    formatter: function(value) { return value; }
                }
            },
            scales: {
                x: { display: false, max: 130 },
                y: { grid: { display: false }, ticks: { font: { weight: '600' } } }
            },
            layout: { padding: { right: 30 } }
        }
    });
}