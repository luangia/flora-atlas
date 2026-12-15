// Colours are readable, and search forgives what people really type.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { colors, textColors } from '../src/lib/tokens.ts';
import { plantSearch } from '../src/lib/search.ts';

/** WCAG contrast between two colours, from 1 to 21. */
function contrast(a: string, b: string): number {
	const light = (hex: string) => {
		const [r, g, bl] = [1, 3, 5]
			.map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
			.map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
		return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
	};
	const [high, low] = [light(a), light(b)].sort((x, y) => y - x);
	return (high + 0.05) / (low + 0.05);
}

test('every text colour meets WCAG AA on both papers', () => {
	for (const text of textColors) {
		for (const paper of ['paper', 'paper-deep'] as const) {
			const ratio = contrast(colors[text], colors[paper]);
			assert.ok(ratio >= 4.5, `${text} on ${paper} is only ${ratio.toFixed(2)}`);
		}
	}
});

const plants = [
	{ slug: 'w', name: 'Welwitschia mirabilis', common_name: 'Welwitschia', other_names: ['Tumboa bainesii'], family: 'Welwitschiaceae' },
	{ slug: 'c', name: 'Coffea arabica', common_name: 'Arabica coffee', other_names: ['Café', 'Coffea vulgaris'], family: 'Rubiaceae' },
	{ slug: 'l', name: 'Lysimachia minoricensis', common_name: null, other_names: ['Loosestrife of Minorca'], family: 'Primulaceae' },
];
const search = plantSearch(plants);

for (const [query, slug] of [
	['welwitschia', 'w'],
	['welwichia', 'w'], // two letters missing
	['tumboa', 'w'], // synonym
	['arabica cofee', 'c'],
	['cafe', 'c'], // accent left out
	['lysim', 'l'], // still typing
	['loosestrife', 'l'],
]) {
	test(`searching "${query}" finds one plant`, () => assert.deepEqual(search(query), [slug]));
}

test('an unrelated word finds nothing', () => assert.deepEqual(search('oak'), []));
