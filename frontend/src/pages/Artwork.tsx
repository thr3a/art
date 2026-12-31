import {
  Alert,
  Anchor,
  Button,
  Center,
  Container,
  Grid,
  Group,
  Image,
  Loader,
  Stack,
  Table,
  Text,
  Title
} from '@mantine/core';
import { IconArrowLeft } from '@tabler/icons-react';
import { type ReactNode, useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { type ArtworkDetail, artistLabel, fetchArtwork, imageUrl } from '../api';
import { AskClaude } from '../components/AskClaude';
import { BookmarkIcon } from '../components/BookmarkIcon';
import { FameBreakdown } from '../components/FameBreakdown';
import { SaveToListModal } from '../components/SaveToListModal';

// 表に出す項目。size は size_x と size_y を1行にまとめたもの
type Field =
  | 'artist_name'
  | 'year_as_string'
  | 'style'
  | 'genre'
  | 'location'
  | 'size'
  | 'content_id'
  | 'artist_slug'
  | 'artwork_url'
  | 'source_image_url';

const FIELD_LABELS: [Field, string][] = [
  ['artist_name', '作者'],
  ['year_as_string', '制作年'],
  ['style', 'スタイル'],
  ['genre', 'ジャンル'],
  ['location', '所蔵'],
  ['size', 'サイズ'],
  ['content_id', 'content_id'],
  ['artist_slug', 'artist_slug'],
  ['artwork_url', 'WikiArt'],
  ['source_image_url', '元画像']
];

// size_x が横、size_y が縦。元データは '80.0' のような表記なので末尾の .0 を落とす
const sizeLabel = (art: ArtworkDetail): string | null => {
  if (!art.size_x && !art.size_y) return null;
  const cm = (v: string | null) => (v ? `${Number(v)} cm` : '不明');
  return `縦 ${cm(art.size_y)} × 横 ${cm(art.size_x)}`;
};

// 一覧の絞り込みにそのまま使える項目
const FILTERABLE: Partial<Record<Field, string>> = { artist_name: 'artist_name', style: 'style', genre: 'genre' };

const renderValue = (field: Field, text: string, artistNameJa: string | null): ReactNode => {
  const filterKey = FILTERABLE[field];
  if (filterKey) {
    const artist = artistNameJa ? `${artistNameJa} (${text})` : artistLabel(text);
    const label = field === 'artist_name' ? artist : text;
    return (
      <Anchor component={Link} to={`/?${new URLSearchParams({ [filterKey]: text }).toString()}`}>
        {label}
      </Anchor>
    );
  }
  if (field === 'artwork_url' || field === 'source_image_url') {
    return (
      <Anchor href={text} target='_blank' rel='noreferrer' style={{ wordBreak: 'break-all' }}>
        {text}
      </Anchor>
    );
  }
  return <Text style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{text}</Text>;
};

const isFromState = (v: unknown): v is { from: string } =>
  typeof v === 'object' && v !== null && 'from' in v && typeof v.from === 'string';

export default function Artwork() {
  const { id = '' } = useParams();
  const location = useLocation();
  const [art, setArt] = useState<ArtworkDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // 一覧やリストから来たときは元のページ (検索条件・ページ番号込み) に戻す
  const backTo = isFromState(location.state) && location.state.from ? location.state.from : '/';

  useEffect(() => {
    const ctrl = new AbortController();
    setArt(null);
    setError(null);
    fetchArtwork(id, ctrl.signal)
      .then(setArt)
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setError(`作品の取得に失敗しました: ${String(e)}`);
      });
    return () => ctrl.abort();
  }, [id]);

  const content = () => {
    if (error) return <Alert color='red'>{error}</Alert>;
    if (!art)
      return (
        <Center py='xl'>
          <Loader />
        </Center>
      );
    return (
      <Grid gap='lg'>
        <Grid.Col span={{ base: 12, md: 7 }}>
          <Anchor href={imageUrl(art.id)} target='_blank' rel='noreferrer'>
            <Image src={imageUrl(art.id)} alt={art.title ?? ''} fit='contain' mah='85vh' bg='gray.1' />
          </Anchor>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 5 }}>
          <Stack gap='xs'>
            <Group justify='space-between' wrap='nowrap' align='flex-start'>
              <Title order={3}>{art.title ?? '(無題)'}</Title>
              <Button
                variant={art.bookmarked ? 'filled' : 'default'}
                leftSection={<BookmarkIcon bookmarked={art.bookmarked} size={16} />}
                onClick={() => setSaving(true)}
                style={{ flexShrink: 0 }}
              >
                {art.bookmarked ? '保存済み' : '保存'}
              </Button>
            </Group>
            <AskClaude art={art} />
            <FameBreakdown fame={art.fame} />
            <Table withRowBorders verticalSpacing='xs'>
              <Table.Tbody>
                {FIELD_LABELS.map(([field, label]) => {
                  const value = field === 'size' ? sizeLabel(art) : art[field];
                  return (
                    <Table.Tr key={field}>
                      <Table.Th w={110} style={{ verticalAlign: 'top', whiteSpace: 'nowrap' }}>
                        {label}
                      </Table.Th>
                      <Table.Td>
                        {value ? renderValue(field, value, art.artist_name_ja) : <Text c='dimmed'>不明</Text>}
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Stack>
        </Grid.Col>
      </Grid>
    );
  };

  return (
    <Container size='xl' py='md'>
      <Stack>
        <div>
          <Button component={Link} to={backTo} variant='subtle' leftSection={<IconArrowLeft size={16} />}>
            戻る
          </Button>
        </div>
        {content()}
      </Stack>
      <SaveToListModal
        artId={saving && art ? art.id : null}
        onClose={() => setSaving(false)}
        onBookmarkedChange={(_, bookmarked) => setArt((prev) => (prev ? { ...prev, bookmarked } : prev))}
      />
    </Container>
  );
}
