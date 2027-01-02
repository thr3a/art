import { ActionIcon, Alert, Anchor, Box, Button, Center, Chip, Group, Loader, Stack, Text } from '@mantine/core';
import { useDebouncedCallback } from '@mantine/hooks';
import { IconArrowLeft } from '@tabler/icons-react';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  type ArtworkSummary,
  artistLabel,
  fetchArtworks,
  imageUrl,
  PAGE_SIZE,
  randomSeed,
  THUMB_PLACEHOLDER,
  thumbUrl
} from '../api';
import { BookmarkIcon } from '../components/BookmarkIcon';
import { SaveToListModal } from '../components/SaveToListModal';

// 今の絵の前後で、画像を読み込んでおく枚数
const IMAGES_BEFORE = 1;
const IMAGES_AFTER = 3;
// 今の絵からこの枚数だけ先・手前の作品情報が無ければ取りに行く
const ITEMS_MARGIN = 20;

const pageOf = (index: number) => Math.floor(Math.max(0, index) / PAGE_SIZE);

const posOf = (params: URLSearchParams) => {
  const pos = Number(params.get('pos'));
  return Number.isInteger(pos) && pos >= 0 ? pos : 0;
};

const fetchPage = (page: number, seed: string, famous: boolean, signal: AbortSignal) => {
  const api = new URLSearchParams({
    sort: 'random',
    seed,
    painting_only: 'true',
    limit: String(PAGE_SIZE),
    offset: String(page * PAGE_SIZE)
  });
  if (famous) api.set('famous', 'true');
  return fetchArtworks(api, signal);
};

type SlideProps = {
  item: ArtworkSummary;
  onBookmarkClick: () => void;
};

const Slide = ({ item, onBookmarkClick }: SlideProps) => {
  const [loaded, setLoaded] = useState(false);

  return (
    <>
      {/* サムネイルを先に出し、元画像が読み込めたら上に重ねる */}
      <Box
        component='img'
        src={thumbUrl(item.id)}
        alt=''
        pos='absolute'
        inset={0}
        w='100%'
        h='100%'
        style={{ objectFit: 'contain' }}
        onError={(e) => {
          e.currentTarget.src = THUMB_PLACEHOLDER;
        }}
      />
      <Box
        component='img'
        src={imageUrl(item.id)}
        alt={item.title ?? ''}
        pos='absolute'
        inset={0}
        w='100%'
        h='100%'
        opacity={loaded ? 1 : 0}
        style={{ objectFit: 'contain' }}
        onLoad={() => setLoaded(true)}
      />
      <Group
        pos='absolute'
        bottom={0}
        left={0}
        right={0}
        px='md'
        pb='lg'
        pt={60}
        gap='md'
        wrap='nowrap'
        align='flex-end'
        justify='space-between'
        style={{ background: 'linear-gradient(transparent, rgba(0, 0, 0, 0.75))' }}
      >
        <Anchor
          component={Link}
          to={`/artworks/${item.id}`}
          target='_blank'
          rel='noopener'
          c='white'
          underline='never'
          miw={0}
        >
          <Text fw='bold' lineClamp={2}>
            {item.title ?? '(無題)'}
          </Text>
          <Text size='sm' lineClamp={1}>
            {item.artist_name_ja ?? artistLabel(item.artist_name)}
            {item.year ? ` · ${item.year}` : ''}
          </Text>
        </Anchor>
        <ActionIcon
          size={52}
          variant={item.bookmarked ? 'filled' : 'white'}
          color={item.bookmarked ? 'blue' : 'dark'}
          aria-label='リストに保存'
          title='リストに保存'
          onClick={onBookmarkClick}
        >
          <BookmarkIcon bookmarked={item.bookmarked} size={28} />
        </ActionIcon>
      </Group>
    </>
  );
};

type FeedProps = {
  seed: string;
  famous: boolean;
  initialPos: number;
  onPosChange: (pos: number) => void;
};

const Feed = ({ seed, famous, initialPos, onPosChange }: FeedProps) => {
  const scrollRef = useRef<HTMLDivElement>(null);
  const indexRef = useRef(initialPos);
  const [index, setIndex] = useState(initialPos);
  // 途中の位置から再開できるよう、取得済みのページだけを番号で持つ
  const [pages, setPages] = useState<Record<number, ArtworkSummary[]>>({});
  const [total, setTotal] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveTarget, setSaveTarget] = useState<number | null>(null);

  const lastPage = pageOf(index + ITEMS_MARGIN);
  const count = Math.min(total ?? Number.POSITIVE_INFINITY, (lastPage + 1) * PAGE_SIZE);
  // 今見ているページを最優先で、1 ページずつ取得する
  const missingPage = [pageOf(index), lastPage, pageOf(index - ITEMS_MARGIN)].find(
    (p) => !pages[p] && (total === null || p * PAGE_SIZE < total)
  );

  useEffect(() => {
    if (missingPage === undefined || error) return;
    const ctrl = new AbortController();
    fetchPage(missingPage, seed, famous, ctrl.signal)
      .then((res) => {
        setPages((prev) => ({ ...prev, [missingPage]: res.items }));
        setTotal(res.total);
      })
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setError(`作品の取得に失敗しました: ${String(e)}`);
      });
    return () => ctrl.abort();
  }, [missingPage, seed, famous, error]);

  // 最初の位置へ移動する。画面の回転などで高さが変わったときも同じ絵に合わせ直す
  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const sync = () => {
      el.scrollTop = indexRef.current * el.getBoundingClientRect().height;
    };
    sync();
    const observer = new ResizeObserver(sync);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const next = Math.round(el.scrollTop / el.getBoundingClientRect().height);
    if (next === indexRef.current) return;
    indexRef.current = next;
    setIndex(next);
    onPosChange(next);
  };

  const setBookmarked = (artId: number, bookmarked: boolean) =>
    setPages((prev) =>
      Object.fromEntries(
        Object.entries(prev).map(([page, items]) => [
          page,
          items.map((i) => (i.id === artId ? { ...i, bookmarked } : i))
        ])
      )
    );

  const renderSlide = (i: number) => {
    if (i < index - IMAGES_BEFORE || i > index + IMAGES_AFTER) return null;
    const item = pages[pageOf(i)]?.[i % PAGE_SIZE];
    if (item) return <Slide key={item.id} item={item} onBookmarkClick={() => setSaveTarget(item.id)} />;
    if (error) return null;
    return (
      <Center h='100%'>
        <Loader color='gray' />
      </Center>
    );
  };

  return (
    <>
      <Box
        ref={scrollRef}
        h='100%'
        onScroll={handleScroll}
        style={{
          overflowY: 'scroll',
          overscrollBehavior: 'contain',
          scrollSnapType: 'y mandatory',
          scrollbarWidth: 'none'
        }}
      >
        {Array.from({ length: count }, (_, i) => (
          <Box key={i} pos='relative' h='100%' style={{ scrollSnapAlign: 'start', scrollSnapStop: 'always' }}>
            {renderSlide(i)}
          </Box>
        ))}
      </Box>
      {total === 0 && (
        <Center pos='absolute' inset={0}>
          <Text c='white'>該当する作品がありません</Text>
        </Center>
      )}
      {error && (
        <Center pos='absolute' inset={0} p='md'>
          <Alert color='red' variant='white'>
            <Stack gap='xs'>
              {error}
              <Button onClick={() => setError(null)}>再試行</Button>
            </Stack>
          </Alert>
        </Center>
      )}
      <SaveToListModal artId={saveTarget} onClose={() => setSaveTarget(null)} onBookmarkedChange={setBookmarked} />
    </>
  );
};

// スマホ向けに、ランダムな絵画を縦スワイプで 1 枚ずつ見るページ。
// 並び (seed) と位置 (pos) を URL に持ち、再読み込みしても同じ絵から続ける
export default function Reels() {
  const [params, setParams] = useSearchParams();
  const seed = params.get('seed');
  const famous = params.get('famous') === '1';

  // URL に seed が無ければ新しい並びを作る。履歴は増やさない
  useEffect(() => {
    if (seed) return;
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.set('seed', String(randomSeed()));
        next.delete('pos');
        return next;
      },
      { replace: true }
    );
  }, [seed, setParams]);

  // Safari は履歴の書き換え回数に上限があるので、スワイプが落ち着いてから URL に反映する
  const savePos = useDebouncedCallback((pos: number) => {
    const next = new URLSearchParams(params);
    next.set('pos', String(pos));
    setParams(next, { replace: true });
  }, 300);

  const toggleFamous = (checked: boolean) => {
    savePos.cancel();
    const next = new URLSearchParams({ seed: String(randomSeed()) });
    if (checked) next.set('famous', '1');
    setParams(next, { replace: true });
  };

  return (
    <Box pos='fixed' inset={0} h='100dvh' bg='black'>
      {seed && (
        // 並びが変わったら最初から作り直す
        <Feed key={`${seed}-${famous}`} seed={seed} famous={famous} initialPos={posOf(params)} onPosChange={savePos} />
      )}
      <Group pos='absolute' top={0} left={0} right={0} p='sm' justify='space-between' style={{ pointerEvents: 'none' }}>
        <ActionIcon
          component={Link}
          to='/'
          size='lg'
          variant='white'
          color='dark'
          aria-label='ホームに戻る'
          title='ホームに戻る'
          style={{ pointerEvents: 'auto' }}
        >
          <IconArrowLeft size={20} />
        </ActionIcon>
        <Box style={{ pointerEvents: 'auto' }}>
          <Chip checked={famous} onChange={toggleFamous}>
            有名な絵だけ
          </Chip>
        </Box>
      </Group>
    </Box>
  );
}
