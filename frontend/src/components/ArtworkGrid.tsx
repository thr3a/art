import { ActionIcon, AspectRatio, Box, Card, Image, SimpleGrid, Text } from '@mantine/core';
import { Link } from 'react-router-dom';
import { type ArtworkSummary, artistLabel, THUMB_PLACEHOLDER, thumbUrl } from '../api';
import { BookmarkIcon } from './BookmarkIcon';

type Props = {
  items: ArtworkSummary[];
  // 詳細ページの「戻る」で戻す先 (今のページのパスとクエリ)
  from: string;
  loading?: boolean;
  onBookmarkClick: (item: ArtworkSummary) => void;
};

export const ArtworkGrid = ({ items, from, loading = false, onBookmarkClick }: Props) => (
  <SimpleGrid cols={{ base: 2, xs: 3, sm: 4, md: 5, lg: 6 }} spacing='sm' opacity={loading ? 0.5 : 1}>
    {items.map((item) => (
      // 保存ボタンはカード (リンク) の外に重ねる。中に置くとクリックで詳細へ遷移してしまう
      <Box key={item.id} pos='relative'>
        <Card
          component={Link}
          to={`/artworks/${item.id}`}
          state={{ from }}
          target='_blank'
          rel='noopener'
          padding='xs'
          withBorder
          h='100%'
        >
          <Card.Section>
            <AspectRatio ratio={1}>
              <Image
                src={thumbUrl(item.id)}
                fallbackSrc={THUMB_PLACEHOLDER}
                alt={item.title ?? ''}
                fit='cover'
                loading='lazy'
                bg='gray.1'
              />
            </AspectRatio>
          </Card.Section>
          <Box pt='xs'>
            <Text size='sm' lineClamp={1} title={item.title ?? ''}>
              {item.title ?? '(無題)'}
            </Text>
            <Text size='xs' c='dimmed' lineClamp={1}>
              {item.artist_name_ja ?? artistLabel(item.artist_name)}
              {item.year ? ` · ${item.year}` : ''}
            </Text>
          </Box>
        </Card>
        <ActionIcon
          pos='absolute'
          top={6}
          right={6}
          variant={item.bookmarked ? 'filled' : 'white'}
          color={item.bookmarked ? 'blue' : 'dark'}
          aria-label='リストに保存'
          title='リストに保存'
          onClick={() => onBookmarkClick(item)}
        >
          <BookmarkIcon bookmarked={item.bookmarked} size={16} />
        </ActionIcon>
      </Box>
    ))}
  </SimpleGrid>
);
