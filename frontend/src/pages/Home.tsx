import {
  ActionIcon,
  Alert,
  Button,
  Center,
  Checkbox,
  Chip,
  Container,
  Group,
  Loader,
  NumberInput,
  Pagination,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title
} from '@mantine/core';
import { IconArrowsShuffle, IconBookmarks, IconDeviceMobile, IconSearch } from '@tabler/icons-react';
import { type FormEvent, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  type ArtistFacetValue,
  type ArtworkList,
  type Facets,
  type FacetValue,
  fetchArtworks,
  fetchFacets,
  isSort,
  PAGE_SIZE,
  randomSeed,
  type Sort
} from '../api';
import { ArtworkGrid } from '../components/ArtworkGrid';
import { SaveToListModal } from '../components/SaveToListModal';

const SORT_OPTIONS: { value: Sort; label: string }[] = [
  { value: 'id', label: 'ID 順' },
  { value: 'year', label: '制作年 (古い順)' },
  { value: 'year_desc', label: '制作年 (新しい順)' },
  { value: 'famous', label: '有名順' },
  { value: 'random', label: 'ランダム' }
];

// URL に sort が無いときの並び順
const DEFAULT_SORT: Sort = 'famous';

const sortOf = (params: URLSearchParams): Sort => {
  const sort = params.get('sort');
  return isSort(sort) ? sort : DEFAULT_SORT;
};

const FILTER_KEYS = ['q', 'artist_name', 'style', 'genre', 'year_from', 'year_to', 'year_unknown'] as const;

// 年代の一発指定。押すと制作年 (から/まで) をこの範囲にする
const ERAS: { label: string; from: number | null; to: number }[] = [
  { label: '1500年より前', from: null, to: 1499 },
  ...[1500, 1600, 1700, 1800, 1900, 2000].map((y) => ({ label: `${y}年代`, from: y, to: y + 99 }))
];

// 彫刻・写真などと習作は既定で除外する。URL に all_genres=1 があるときだけ含める
const isPaintingOnly = (params: URLSearchParams) => params.get('all_genres') !== '1';

const isFamousOnly = (params: URLSearchParams) => params.get('famous') === '1';

const toOptions = (values: FacetValue[] | undefined) =>
  (values ?? []).map((f) => ({ value: f.value, label: `${f.value} (${f.count})` }));

// Select はラベルの文字で候補を絞るので、日本語でも元の名前でも探せるよう両方を入れる
const toArtistOptions = (values: ArtistFacetValue[] | undefined) =>
  (values ?? []).map((f) => ({
    value: f.value,
    label: `${f.name_ja ? `${f.name_ja} / ` : ''}${f.value} (${f.count})`
  }));

const pageOf = (params: URLSearchParams) => {
  const page = Number(params.get('page'));
  return Number.isInteger(page) && page >= 1 ? page : 1;
};

// URL クエリから API へ渡すパラメータを組み立てる
const toApiParams = (params: URLSearchParams) => {
  const api = new URLSearchParams();
  for (const key of FILTER_KEYS) {
    const v = params.get(key);
    if (v) api.set(key, v);
  }
  api.set('sort', sortOf(params));
  const seed = params.get('seed');
  if (seed) api.set('seed', seed);
  if (isPaintingOnly(params)) api.set('painting_only', 'true');
  if (isFamousOnly(params)) api.set('famous', 'true');
  api.set('limit', String(PAGE_SIZE));
  api.set('offset', String((pageOf(params) - 1) * PAGE_SIZE));
  return api;
};

type FiltersProps = {
  params: URLSearchParams;
  facets: Facets | null;
  onChange: (updates: Record<string, string | null>) => void;
};

// 入力途中の値は手元に持ち、Enter か検索ボタンで URL に反映する
const Filters = ({ params, facets, onChange }: FiltersProps) => {
  const [q, setQ] = useState(params.get('q') ?? '');
  const [yearFrom, setYearFrom] = useState<string | number>(params.get('year_from') ?? '');
  const [yearTo, setYearTo] = useState<string | number>(params.get('year_to') ?? '');
  const sort = sortOf(params);
  const isEra = (era: (typeof ERAS)[number]) =>
    params.get('year_from') === (era.from === null ? null : String(era.from)) &&
    params.get('year_to') === String(era.to);
  const isYearUnknown = params.get('year_unknown') === '1';

  const textUpdates = () => ({
    q: q.trim() || null,
    year_from: yearFrom === '' ? null : String(yearFrom),
    year_to: yearTo === '' ? null : String(yearTo),
    // 制作年を入力したら「不明」の絞り込みは外す (両立しない)
    year_unknown: isYearUnknown && yearFrom === '' && yearTo === '' ? '1' : null
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    onChange(textUpdates());
  };

  const facetSelect = (
    key: 'artist_name' | 'style' | 'genre',
    label: string,
    data: { value: string; label: string }[]
  ) => (
    <Select
      label={label}
      placeholder='すべて'
      data={data}
      value={params.get(key)}
      onChange={(v) => onChange({ ...textUpdates(), [key]: v })}
      searchable
      clearable
      limit={200}
      nothingFoundMessage='該当なし'
      disabled={!facets}
    />
  );

  return (
    <form onSubmit={submit}>
      <Stack gap='xs'>
        <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }} spacing='xs'>
          <TextInput
            label='キーワード'
            placeholder='タイトル・作者・タグ・説明'
            value={q}
            onChange={(e) => setQ(e.currentTarget.value)}
          />
          {facetSelect('artist_name', '作者', toArtistOptions(facets?.artist_name))}
          {facetSelect('style', 'スタイル', toOptions(facets?.style))}
          {facetSelect('genre', 'ジャンル', toOptions(facets?.genre))}
        </SimpleGrid>
        <Group gap='xs' align='flex-end'>
          <NumberInput label='制作年 (から)' w={140} value={yearFrom} onChange={setYearFrom} allowDecimal={false} />
          <NumberInput label='制作年 (まで)' w={140} value={yearTo} onChange={setYearTo} allowDecimal={false} />
          <Select
            label='並び順'
            w={180}
            data={SORT_OPTIONS}
            value={sort}
            allowDeselect={false}
            onChange={(v) =>
              onChange({
                ...textUpdates(),
                sort: v === DEFAULT_SORT ? null : v,
                seed: v === 'random' ? String(randomSeed()) : null
              })
            }
          />
          {sort === 'random' && (
            <ActionIcon
              size='lg'
              variant='default'
              aria-label='シャッフル'
              onClick={() => onChange({ ...textUpdates(), seed: String(randomSeed()) })}
            >
              <IconArrowsShuffle size={18} />
            </ActionIcon>
          )}
          <Button type='submit' leftSection={<IconSearch size={16} />}>
            検索
          </Button>
          <Button variant='subtle' color='gray' component={Link} to='/'>
            リセット
          </Button>
        </Group>
        <Group gap='xs'>
          {ERAS.map((era) => {
            const active = isEra(era);
            return (
              <Chip
                key={era.label}
                size='xs'
                checked={active}
                // 選択中の年代をもう一度押すと解除する
                onChange={() =>
                  onChange({
                    ...textUpdates(),
                    year_from: active || era.from === null ? null : String(era.from),
                    year_to: active ? null : String(era.to),
                    year_unknown: null
                  })
                }
              >
                {era.label}
              </Chip>
            );
          })}
          <Chip
            size='xs'
            checked={isYearUnknown}
            onChange={() =>
              onChange({
                ...textUpdates(),
                year_from: null,
                year_to: null,
                year_unknown: isYearUnknown ? null : '1'
              })
            }
          >
            不明
          </Chip>
        </Group>
        <Group>
          <Checkbox
            label='絵画のみ'
            checked={isPaintingOnly(params)}
            onChange={(e) => onChange({ ...textUpdates(), all_genres: e.currentTarget.checked ? null : '1' })}
          />
          <Checkbox
            label='有名な絵だけ (1400〜1950年の西洋絵画)'
            checked={isFamousOnly(params)}
            onChange={(e) => onChange({ ...textUpdates(), famous: e.currentTarget.checked ? '1' : null })}
          />
        </Group>
      </Stack>
    </form>
  );
};

export default function Home() {
  const [params, setParams] = useSearchParams();
  const [facets, setFacets] = useState<Facets | null>(null);
  const [list, setList] = useState<ArtworkList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [saveTarget, setSaveTarget] = useState<number | null>(null);
  const search = params.toString();
  const page = pageOf(params);

  useEffect(() => {
    const ctrl = new AbortController();
    fetchFacets(ctrl.signal)
      .then(setFacets)
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setError(`候補の取得に失敗しました: ${String(e)}`);
      });
    return () => ctrl.abort();
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    fetchArtworks(toApiParams(new URLSearchParams(search)), ctrl.signal)
      .then((res) => {
        setList(res);
        setError(null);
      })
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setError(`一覧の取得に失敗しました: ${String(e)}`);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
  }, [search]);

  // 条件を変えたら 1 ページ目に戻す
  const updateFilters = (updates: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(updates)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    next.delete('page');
    setParams(next);
  };

  const changePage = (p: number) => {
    const next = new URLSearchParams(params);
    if (p === 1) next.delete('page');
    else next.set('page', String(p));
    setParams(next);
    window.scrollTo({ top: 0 });
  };

  const setBookmarked = (artId: number, bookmarked: boolean) =>
    setList((prev) =>
      prev ? { ...prev, items: prev.items.map((i) => (i.id === artId ? { ...i, bookmarked } : i)) } : prev
    );

  const totalPages = list ? Math.max(1, Math.ceil(list.total / PAGE_SIZE)) : 1;

  return (
    <Container size='xl' py='md'>
      <Stack>
        <Group justify='space-between'>
          <Title order={2}>
            <Link to='/' style={{ color: 'inherit', textDecoration: 'none' }}>
              WikiArt Viewer
            </Link>
          </Title>
          <Group gap='xs'>
            <Button component={Link} to='/reels' variant='default' leftSection={<IconDeviceMobile size={16} />}>
              リール
            </Button>
            <Button component={Link} to='/lists' variant='default' leftSection={<IconBookmarks size={16} />}>
              リスト
            </Button>
          </Group>
        </Group>
        {/* URL が変わったら入力欄を URL の値で作り直す */}
        <Filters key={search} params={params} facets={facets} onChange={updateFilters} />
        {error && <Alert color='red'>{error}</Alert>}
        {list && (
          <Group justify='space-between'>
            <Text size='sm' c='dimmed'>
              {list.total.toLocaleString()} 件中 {list.total === 0 ? 0 : list.offset + 1} -{' '}
              {Math.min(list.offset + PAGE_SIZE, list.total)} 件
            </Text>
            {loading && <Loader size='xs' />}
          </Group>
        )}
        {!list && loading && (
          <Center py='xl'>
            <Loader />
          </Center>
        )}
        {list && (
          <ArtworkGrid
            items={list.items}
            from={search ? `/?${search}` : '/'}
            loading={loading}
            onBookmarkClick={(item) => setSaveTarget(item.id)}
          />
        )}
        {list && list.total > PAGE_SIZE && (
          <Center>
            <Pagination total={totalPages} value={page} onChange={changePage} siblings={2} />
          </Center>
        )}
      </Stack>
      <SaveToListModal artId={saveTarget} onClose={() => setSaveTarget(null)} onBookmarkedChange={setBookmarked} />
    </Container>
  );
}
