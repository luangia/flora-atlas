// Draws the map. Everything it shows is also written on the page, so a failure here is not fatal.
import { AttributionControl, Map, NavigationControl, addProtocol, setWorkerUrl } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import { Protocol } from 'pmtiles';
import { SWITCHES, mapStyle, type MapPlant } from '../lib/map-style';

const container = document.querySelector<HTMLElement>('#map')!;
const figure = container.closest('figure')!;
const plant = JSON.parse(container.dataset.plant!) as MapPlant;
const base = new URL(import.meta.env.BASE_URL, location.href).href;

try {
	setWorkerUrl(workerUrl);
	addProtocol('pmtiles', new Protocol().tile);
	const [west, south, east, north] = plant.bounds;
	const map = new Map({
		container,
		style: mapStyle(plant, base),
		bounds: [west, south, east, north],
		fitBoundsOptions: { padding: 40, maxZoom: 7 },
		maxZoom: 9,
		attributionControl: false,
		// Let the page scroll past the map; zooming takes ctrl/⌘ or two fingers.
		cooperativeGestures: true,
	});
	map.addControl(new AttributionControl({ compact: false }));
	map.addControl(new NavigationControl({ showCompass: false }), 'top-right');
	map.on('error', (event) => console.error('Map:', event.error));
	map.once('load', () => {
		figure.dataset.state = 'ready';
		for (const input of figure.querySelectorAll<HTMLInputElement>('input[data-switch]')) {
			const layers = SWITCHES[input.dataset.switch as keyof typeof SWITCHES];
			const apply = () => {
				for (const id of layers) {
					map.setLayoutProperty(id, 'visibility', input.checked ? 'visible' : 'none');
				}
			};
			input.addEventListener('change', apply);
			apply(); // browsers can restore a switch's old position after a reload
		}
	});
} catch (error) {
	console.error('Map:', error);
	figure.dataset.state = 'failed';
}
