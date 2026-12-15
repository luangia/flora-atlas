// Which layers a plant's map shows at first. Run with `make web-test`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { SWITCHES, mapStyle, type MapPlant } from '../src/lib/map-style.ts';

const plant: MapPlant = { slug: 'x', supported: [], uncertain: [], bounds: [0, 0, 1, 1] };
const optional: string[] = [...SWITCHES.range, ...SWITCHES.borders];

const visible = (p: MapPlant) =>
	mapStyle(p, '/').layers.filter((l) => l.layout?.visibility !== 'none').map((l) => l.id);

test('a plant with researched regions shows no borders and no recorded area', () => {
	for (const p of [{ ...plant, supported: [1] }, { ...plant, uncertain: [1] }]) {
		assert.deepEqual(visible(p).filter((id) => optional.includes(id)), []);
	}
});

test('a plant without them shows its recorded area and dashed borders', () => {
	assert.ok(optional.every((id) => visible(plant).includes(id)));
	for (const layer of mapStyle(plant, '/').layers) {
		if (layer.id.startsWith('borders')) assert.ok((layer.paint as any)['line-dasharray']);
	}
});

test('every use of the borders layer is behind the switch', () => {
	const using = mapStyle(plant, '/').layers.filter((l) => (l as any)['source-layer'] === 'borders');
	assert.deepEqual(using.map((l) => l.id), [...SWITCHES.borders]);
});
