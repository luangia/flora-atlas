// Finds plants by any of their names, forgiving accents and small spelling mistakes.
import MiniSearch from 'minisearch';
import type { PlantSummary } from '../generated/contract';

const plain = (word: string) => word.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

/** Returns the slugs of matching plants, best first. */
export function plantSearch(plants: PlantSummary[]): (query: string) => string[] {
	const index = new MiniSearch<PlantSummary>({
		idField: 'slug',
		fields: ['name', 'common_name', 'other_names', 'family'],
		extractField: (plant, field) => {
			const value = plant[field as keyof PlantSummary];
			return Array.isArray(value) ? value.join(' ') : (value ?? '');
		},
		processTerm: (term) => plain(term) || null,
		searchOptions: {
			boost: { name: 3, common_name: 3, other_names: 2 },
			combineWith: 'AND',
			prefix: true,
			// One mistake in four letters, so short words must be nearly right.
			fuzzy: 0.25,
		},
	});
	index.addAll(plants);
	return (query) => index.search(query).map((result) => result.id as string);
}
