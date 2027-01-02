// 開いているページと同じホストの 41000 番で API が待ち受けている前提。VITE_API_BASE で上書きできる
export const API_BASE: string =
  import.meta.env.VITE_API_BASE ?? `${window.location.protocol}//${window.location.hostname}:41000`;

export const PAGE_SIZE = 60;

export type ArtworkSummary = {
  id: number;
  title: string | null;
  artist_name: string | null;
  // 日本語表記。分からない作者は null
  artist_name_ja: string | null;
  year: string | null;
  width: number | null;
  height: number | null;
  // どれかのリストに入っているか
  bookmarked: boolean;
};

export type ArtworkList = {
  total: number;
  limit: number;
  offset: number;
  items: ArtworkSummary[];
};

// score は 0〜2。p0 / p1 / p2 は 3 段階それぞれの確率
export type FameScore = {
  score: number;
  p0: number;
  p1: number;
  p2: number;
};

export type Fame = {
  // 画像 + 題名 + 作者名で判定した結果
  withinfo: FameScore;
  // 画像だけで判定した結果
  image_only: FameScore;
};

export type ArtworkDetail = {
  id: number;
  title: string | null;
  artist_name: string | null;
  // 日本語表記。分からない作者は null
  artist_name_ja: string | null;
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
  bookmarked: boolean;
  // 未判定なら null
  fame: Fame | null;
};

export type BookmarkList = {
  id: number;
  name: string;
  description: string;
  // 索引に今ある作品の数
  count: number;
  // 一番新しく追加した作品の id。空なら null
  cover_id: number | null;
  created_at: string;
  updated_at: string;
};

export type ArtworkListMembership = {
  id: number;
  name: string;
  contains: boolean;
};

export type FacetValue = { value: string; count: number };

// name_ja は value (元の作者名) の日本語表記。分からない作者は null
export type ArtistFacetValue = FacetValue & { name_ja: string | null };

export type Facets = {
  style: FacetValue[];
  genre: FacetValue[];
  artist_name: ArtistFacetValue[];
};

export const SORTS = ['id', 'year', 'year_desc', 'famous', 'random'] as const;
export type Sort = (typeof SORTS)[number];

export const isSort = (v: string | null): v is Sort => SORTS.some((s) => s === v);

// 並び順 random の seed
export const randomSeed = () => Math.floor(Math.random() * 1_000_000);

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

type Method = 'POST' | 'PATCH' | 'PUT' | 'DELETE';

const send = async (method: Method, path: string, body?: unknown): Promise<Response> => {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res;
};

const sendJson = async <T>(method: Method, path: string, body?: unknown): Promise<T> => {
  const res = await send(method, path, body);
  // getJson と同じく response_model で形が保証されている
  return (await res.json()) as T;
};

export const fetchLists = (signal?: AbortSignal) => getJson<BookmarkList[]>('/lists', signal);

export const fetchList = (id: string, signal?: AbortSignal) => getJson<BookmarkList>(`/lists/${id}`, signal);

export const fetchListItems = (id: string, params: URLSearchParams, signal?: AbortSignal) =>
  getJson<ArtworkList>(`/lists/${id}/items?${params.toString()}`, signal);

export const createList = (name: string, description = '') =>
  sendJson<BookmarkList>('POST', '/lists', { name, description });

export const updateList = (id: number, changes: { name?: string; description?: string }) =>
  sendJson<BookmarkList>('PATCH', `/lists/${id}`, changes);

export const deleteList = async (id: number) => {
  await send('DELETE', `/lists/${id}`);
};

export const addToList = async (listId: number, artId: number) => {
  await send('PUT', `/lists/${listId}/items/${artId}`);
};

export const removeFromList = async (listId: number, artId: number) => {
  await send('DELETE', `/lists/${listId}/items/${artId}`);
};

export const fetchArtworkLists = (artId: number, signal?: AbortSignal) =>
  getJson<ArtworkListMembership[]>(`/artworks/${artId}/lists`, signal);
