// project_env_script.js

// Mock Data for Environmental Map
const extremeWeatherData = [
    { name: "Ahmedabad", lat: 23.0225, lng: 72.5714, risk: "Heatwave", intensity: 0.95, color: "#EF4444" }, // Red
    { name: "New Delhi", lat: 28.6139, lng: 77.2090, risk: "Heatwave", intensity: 0.85, color: "#F97316" }, // Orange
    { name: "Dubai", lat: 25.2048, lng: 55.2708, risk: "Extreme Heat", intensity: 1.0, color: "#EF4444" }, // Red
    { name: "Moscow", lat: 55.7558, lng: 37.6173, risk: "Coldwave", intensity: 0.9, color: "#3B82F6" },  // Blue
    { name: "Chicago", lat: 41.8781, lng: -87.6298, risk: "Coldwave", intensity: 0.75, color: "#60A5FA" }, // Light Blue
    { name: "Sydney", lat: -33.8688, lng: 151.2093, risk: "Moderate Heat", intensity: 0.5, color: "#FACC15" }, // Yellow
    { name: "Phoenix", lat: 33.4484, lng: -112.0740, risk: "Extreme Heat", intensity: 0.95, color: "#EF4444" } // Red
];

let envWorld, envTempChart;

document.addEventListener("DOMContentLoaded", () => {
    initEnvDateTime();
    initAnimatedBars();
    initEnvChart();
    initEnvGlobe();
    setupEnvControls();
});

function initEnvDateTime() {
    const el = document.getElementById('current-datetime');
    if (!el) return;
    setInterval(() => {
        const now = new Date();
        const d = now.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
        const t = now.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
        el.innerText = `${d} • ${t}`;
    }, 1000);
}

function initAnimatedBars() {
    // Slight delay to allow CSS render before animating
    setTimeout(() => {
        const bars = document.querySelectorAll('.risk-fill');
        bars.forEach(bar => {
            const w = bar.getAttribute('data-width');
            if (w) bar.style.width = w;
        });
    }, 300);
}

function initEnvChart() {
    if (typeof Chart === 'undefined') return;
    
    Chart.defaults.color = '#9CA3AF';
    Chart.defaults.font.family = 'Inter';

    const ctx = document.getElementById('envTempChart').getContext('2d');
    
    // Smooth Glowing Gradient
    let grad = ctx.createLinearGradient(0, 0, 0, 200);
    grad.addColorStop(0, `rgba(249, 115, 22, 0.4)`);  // Warning Orange
    grad.addColorStop(1, `rgba(249, 115, 22, 0.0)`);

    envTempChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            datasets: [{
                label: 'Forecast Temp (°C)',
                data: [42, 44, 43, 41, 40, 39, 38],
                borderColor: '#F97316',
                backgroundColor: grad,
                fill: true,
                tension: 0.4, // smooth curve
                pointRadius: 6,
                pointHoverRadius: 8,
                pointBackgroundColor: '#F97316',
                pointBorderColor: '#FFF',
                pointBorderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: { 
                    backgroundColor: 'rgba(17, 24, 39, 0.9)', 
                    titleColor: '#FFF', 
                    bodyColor: '#FFF',
                    callbacks: {
                        label: function(context) { return ` ${context.parsed.y}°C`; }
                    }
                },
                datalabels: { display: false }
            },
            interaction: { mode: 'index', intersect: false },
            scales: {
                x: { grid: { display: false } },
                y: { grid: { color: 'rgba(255,255,255,0.05)' }, min: 30, max: 50, ticks: { callback: function(val){ return val + '°C';} } }
            }
        }
    });
}

function initEnvGlobe() {
    const container = document.getElementById('envMapViz');
    if(!container) return;

    // Use Globe.gl to render Risk Zones via Rings
    envWorld = Globe()
        (container)
        .width(container.clientWidth || window.innerWidth * 0.6)
        .height(container.clientHeight || window.innerHeight * 0.7)
        .globeImageUrl('https://unpkg.com/three-globe/example/img/earth-water.png') // Darker moody map
        .backgroundImageUrl('https://unpkg.com/three-globe/example/img/night-sky.png')
        .showAtmosphere(true)
        .atmosphereColor('#F97316') // Orange atmosphere representing heat
        .atmosphereAltitude(0.2)
        
        // Render Heat Zones using Rings
        .ringsData(extremeWeatherData)
        .ringColor(d => t => d.color) // Constant color
        .ringMaxRadius(d => d.intensity * 8) // Size correlates to intensity
        .ringPropagationSpeed(d => d.intensity * 2)
        .ringRepeatPeriod(d => 1000 / d.intensity)
        
        // Add minimal labels for major extreme cities
        .labelsData(extremeWeatherData)
        .labelLat('lat')
        .labelLng('lng')
        .labelText('name')
        .labelSize(1.5)
        .labelDotRadius(0.5)
        .labelColor(d => '#FFF')
        .labelResolution(2);

    // Initial position focused on India/Middle East heat
    // Altitude increased to reduce globe size slightly, giving more room for analytics cards
    envWorld.pointOfView({ lat: 25, lng: 70, altitude: 2.5 });

    envWorld.controls().autoRotate = true;
    envWorld.controls().autoRotateSpeed = 0.4; // Slow globe rotation
    envWorld.controls().enableDamping = true;
    
    envWorld.controls().addEventListener('change', () => {
        const pov = envWorld.pointOfView();
        document.getElementById('env-lat').innerText = pov.lat.toFixed(4);
        document.getElementById('env-lng').innerText = pov.lng.toFixed(4);
    });
    
    // Resize handler
    window.addEventListener('resize', () => {
        if(container) {
            envWorld.width(container.clientWidth).height(container.clientHeight);
        }
    });

    // Make markers pulse subtly
    setTimeout(() => {
        envWorld.controls().autoRotate = true;
        envWorld.controls().autoRotateSpeed = 0.4;
    }, 1000);
}

function setupEnvControls() {
    document.getElementById('env-zoom-in').addEventListener('click', () => {
        const currentAlti = envWorld.pointOfView().altitude;
        envWorld.pointOfView({ altitude: Math.max(0.5, currentAlti - 0.5) }, 500);
    });
    document.getElementById('env-zoom-out').addEventListener('click', () => {
        const currentAlti = envWorld.pointOfView().altitude;
        envWorld.pointOfView({ altitude: Math.min(5, currentAlti + 0.5) }, 500);
    });
}
