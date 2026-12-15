// The map's look, as data. Every plant shares the same tiles; only the filters differ.
import type { LayerSpecification, StyleSpecification } from 'maplibre-gl';
import { colors, opacity } from './tokens.ts';

export interface MapPlant {
	slug: string;
	/** Ecoregions research says the plant grows in. */
	supported: number[];
	/** The same, where the evidence is uncertain. */
	uncertain: number[];
	bounds: number[];
}

/** Layers that each switch on the page shows or hides. */
export const SWITCHES = {
	range: ['range-fill', 'range-line'],
	borders: ['borders-settled', 'borders-disputed'],
} as const;

/** Without researched regions, the recorded area and today's borders are all we can show. */
export const hasRegions = (p: MapPlant) => p.supported.length + p.uncertain.length > 0;

const SETTLED = 'International boundary (verify)';
const NOT_BORDERS = ['Overlay limit', 'Lease limit'];

export function mapStyle(p: MapPlant, base: string): StyleSpecification {
	const shown = (on: boolean) => ({ visibility: on ? 'visible' : 'none' }) as const;
	const context = !hasRegions(p);
	const tiles = (id: string, layer: string) => ({ id, source: 'atlas', 'source-layer': layer });
	const regions = (ids: number[]) => ['in', ['get', 'eco_id'], ['literal', ids]] as any;

	const layers: LayerSpecification[] = [
		{ id: 'sea', type: 'background', paint: { 'background-color': colors.water } },
		{ ...tiles('land', 'land'), type: 'fill', paint: { 'fill-color': colors.land } },
		{
			id: 'range-fill',
			type: 'fill',
			source: 'range',
			layout: shown(context),
			paint: { 'fill-color': colors.terracotta, 'fill-opacity': opacity.recorded },
		},
		{
			...tiles('regions-supported', 'ecoregions'),
			type: 'fill',
			filter: regions(p.supported),
			paint: { 'fill-color': colors.forest, 'fill-opacity': opacity.supported },
		},
		{
			...tiles('regions-uncertain', 'ecoregions'),
			type: 'fill',
			filter: regions(p.uncertain),
			paint: { 'fill-color': colors.forest, 'fill-opacity': opacity.uncertain },
		},
		{
			...tiles('regions-line', 'ecoregions'),
			type: 'line',
			filter: regions([...p.supported, ...p.uncertain]),
			paint: { 'line-color': colors.forest, 'line-width': 0.8 },
		},
		{ ...tiles('lakes', 'lakes'), type: 'fill', paint: { 'fill-color': colors.water } },
		{
			...tiles('rivers', 'rivers'),
			type: 'line',
			paint: {
				'line-color': colors['water-line'],
				'line-width': ['interpolate', ['linear'], ['zoom'], 2, 0.2, 6, 1],
			},
		},
		{
			...tiles('coast', 'land'),
			type: 'line',
			paint: { 'line-color': colors.rule, 'line-width': 0.6 },
		},
		{
			id: 'range-line',
			type: 'line',
			source: 'range',
			layout: shown(context),
			paint: { 'line-color': colors.terracotta, 'line-width': 0.8, 'line-opacity': 0.6 },
		},
		// Borders are the last and faintest layer: only there to say where this is today.
		{
			...tiles('borders-settled', 'borders'),
			type: 'line',
			filter: ['==', ['get', 'featurecla'], SETTLED],
			layout: shown(context),
			paint: { 'line-color': colors['ink-soft'], 'line-width': 0.8, 'line-opacity': 0.6, 'line-dasharray': [4, 3] },
		},
		{
			...tiles('borders-disputed', 'borders'),
			type: 'line',
			filter: ['!', ['in', ['get', 'featurecla'], ['literal', [SETTLED, ...NOT_BORDERS]]]] as any,
			layout: shown(context),
			paint: { 'line-color': colors['ink-soft'], 'line-width': 0.8, 'line-opacity': 0.6, 'line-dasharray': [1, 3] },
		},
	];

	return {
		version: 8,
		projection: { type: 'globe' },
		sources: {
			atlas: {
				type: 'vector',
				url: `pmtiles://${base}atlas/atlas.pmtiles`,
				attribution:
					'<a href="#sources">RESOLVE Ecoregions (CC BY 4.0) · Natural Earth</a>',
			},
			range: {
				type: 'geojson',
				data: `${base}atlas/plants/${p.slug}.range.geojson`,
				attribution: '<a href="#sources">WCVP, Kew (CC BY 3.0) · WGSRPD (CC BY 4.0)</a>',
			},
		},
		layers,
	};
}
