// 開いているページと同じホストの 41000 番で API が待ち受けている前提。VITE_API_BASE で上書きできる
export const API_BASE: string =
  import.meta.env.VITE_API_BASE ?? `${window.location.protocol}//${window.location.hostname}:41000`;

export const PAGE_SIZE = 60;

export type ArtworkSummary = {
  id: number;
  title: string | null;
  artist_name: string | null;
  year: string | null;
  width: number | null;
  height: number | null;
};

export type ArtworkList = {
  total: number;
  limit: number;
  offset: number;
  items: ArtworkSummary[];
};

export type ArtworkDetail = {
  id: number;
  title: string | null;
  artist_name: string | null;
  completion_year: string | null;
  year_as_string: string | null;
  style: string | null;
  genre: string | null;
  period: string | null;
  material: string | null;
  technique: string | null;
  location: string | null;
  series: string | null;
  size_x: string | null;
  size_y: string | null;
  diameter: string | null;
  width: number | null;
  height: number | null;
  tags: string | null;
  description: string | null;
  content_id: string | null;
  artist_slug: string | null;
  artwork_slug: string | null;
  artwork_url: string | null;
  source_image_url: string | null;
};

export type FacetValue = { value: string; count: number };

export type Facets = {
  style: FacetValue[];
  genre: FacetValue[];
  artist_name: FacetValue[];
};

export const SORTS = ['id', 'year', 'year_desc', 'random'] as const;
export type Sort = (typeof SORTS)[number];

export const isSort = (v: string | null): v is Sort => SORTS.some((s) => s === v);

// 作者不明の作品は artist_name がこの文字になっている
const UNKNOWN_ARTIST = '￿';

export const artistLabel = (name: string | null): string => {
  if (!name || name === UNKNOWN_ARTIST) return '不明';
  return name;
};

export const imageUrl = (id: number): string => `${API_BASE}/artworks/${id}/image`;

// 一覧用の縮小画像 (長辺 400px の WebP)。未生成の作品は 404 になる
export const thumbUrl = (id: number): string => `${API_BASE}/artworks/${id}/thumb`;

// サムネイルが無いときに代わりに表示する透明な画像 (背景色だけが見える)
export const THUMB_PLACEHOLDER = "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='1' height='1'/>";

const getJson = async <T>(path: string, signal?: AbortSignal): Promise<T> => {
  const res = await fetch(`${API_BASE}${path}`, { signal });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  // レスポンスの形は FastAPI の response_model で保証されているので型を信用する
  return (await res.json()) as T;
};

export const fetchArtworks = (params: URLSearchParams, signal?: AbortSignal) =>
  getJson<ArtworkList>(`/artworks?${params.toString()}`, signal);

export const fetchArtwork = (id: string, signal?: AbortSignal) => getJson<ArtworkDetail>(`/artworks/${id}`, signal);

export const fetchFacets = (signal?: AbortSignal) => getJson<Facets>('/facets', signal);
