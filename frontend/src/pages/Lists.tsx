import {
  Alert,
  AspectRatio,
  Box,
  Button,
  Card,
  Center,
  Container,
  Group,
  Image,
  Loader,
  SimpleGrid,
  Stack,
  Text,
  Title
} from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import { IconArrowLeft, IconBookmarks, IconPlus } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { type BookmarkList, createList, fetchLists, THUMB_PLACEHOLDER, thumbUrl } from '../api';
import { ListFormModal } from '../components/ListFormModal';

const EMPTY_FORM = { name: '', description: '' };

const Cover = ({ list }: { list: BookmarkList }) => {
  if (list.cover_id === null)
    return (
      <Center bg='gray.1' c='gray.5'>
        <IconBookmarks size={48} />
      </Center>
    );
  return (
    <Image
      src={thumbUrl(list.cover_id)}
      fallbackSrc={THUMB_PLACEHOLDER}
      alt={list.name}
      fit='cover'
      loading='lazy'
      bg='gray.1'
    />
  );
};

export default function Lists() {
  const navigate = useNavigate();
  const [lists, setLists] = useState<BookmarkList[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, { open, close }] = useDisclosure(false);

  useEffect(() => {
    const ctrl = new AbortController();
    fetchLists(ctrl.signal)
      .then(setLists)
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setError(`リストの取得に失敗しました: ${String(e)}`);
      });
    return () => ctrl.abort();
  }, []);

  const create = async ({ name, description }: { name: string; description: string }) => {
    const created = await createList(name, description);
    navigate(`/lists/${created.id}`);
  };

  const content = () => {
    if (error) return <Alert color='red'>{error}</Alert>;
    if (!lists)
      return (
        <Center py='xl'>
          <Loader />
        </Center>
      );
    if (lists.length === 0)
      return <Text c='dimmed'>リストはまだありません。作品の保存ボタンか「新しいリスト」から作れます。</Text>;
    return (
      <SimpleGrid cols={{ base: 2, sm: 3, md: 4, lg: 5 }} spacing='sm'>
        {lists.map((list) => (
          <Card key={list.id} component={Link} to={`/lists/${list.id}`} padding='xs' withBorder>
            <Card.Section>
              <AspectRatio ratio={1}>
                <Cover list={list} />
              </AspectRatio>
            </Card.Section>
            <Box pt='xs'>
              <Text size='sm' fw='bold' lineClamp={1} title={list.name}>
                {list.name}
              </Text>
              <Text size='xs' c='dimmed'>
                {list.count.toLocaleString()} 件
              </Text>
              {list.description && (
                <Text size='xs' c='dimmed' lineClamp={2}>
                  {list.description}
                </Text>
              )}
            </Box>
          </Card>
        ))}
      </SimpleGrid>
    );
  };

  return (
    <Container size='xl' py='md'>
      <Stack>
        <div>
          <Button component={Link} to='/' variant='subtle' leftSection={<IconArrowLeft size={16} />}>
            作品一覧
          </Button>
        </div>
        <Group justify='space-between'>
          <Title order={2}>リスト</Title>
          <Button leftSection={<IconPlus size={16} />} onClick={open}>
            新しいリスト
          </Button>
        </Group>
        {content()}
      </Stack>
      <ListFormModal
        opened={creating}
        title='新しいリスト'
        submitLabel='作成'
        initial={EMPTY_FORM}
        onClose={close}
        onSubmit={create}
      />
    </Container>
  );
}
