// Filters the list of plants on the home page. Without JavaScript, the whole list simply stays.
import type { PlantSummary } from '../generated/contract';
import { plantSearch } from '../lib/search';

const input = document.querySelector<HTMLInputElement>('#search')!;
const list = document.querySelector<HTMLElement>('#plants')!;
const status = document.querySelector<HTMLElement>('#search-status')!;
const items = new Map([...list.children].map((li) => [(li as HTMLElement).dataset.slug!, li as HTMLElement]));
const all = [...items.keys()];

const response = await fetch(`${import.meta.env.BASE_URL}atlas/atlas.json`);
const { plants } = (await response.json()) as { plants: PlantSummary[] };
const search = plantSearch(plants);

function update() {
	const query = input.value.trim();
	const found = query ? search(query) : all;
	for (const [slug, item] of items) item.hidden = !found.includes(slug);
	list.append(...found.map((slug) => items.get(slug)!)); // best match first
	const count = found.length === 1 ? '1 plant' : `${found.length} plants`;
	status.textContent = !query
		? ''
		: found.length
			? count
			: 'No plant in the atlas has that name. It may just not be included yet.';
}

input.value = new URLSearchParams(location.search).get('q') ?? input.value;
input.addEventListener('input', update);
input.form!.addEventListener('submit', (event) => event.preventDefault());
update();
