import { Alert, Button, Center, Container, Group, Loader, Pagination, Stack, Text, Title } from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import { IconArrowLeft, IconPencil, IconTrash } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  type ArtworkList,
  type BookmarkList,
  deleteList,
  fetchList,
  fetchListItems,
  PAGE_SIZE,
  updateList
} from '../api';
import { ArtworkGrid } from '../components/ArtworkGrid';
import { ListFormModal, type ListFormValues } from '../components/ListFormModal';
import { SaveToListModal } from '../components/SaveToListModal';

const pageOf = (params: URLSearchParams) => {
  const page = Number(params.get('page'));
  return Number.isInteger(page) && page >= 1 ? page : 1;
};

export default function ListDetail() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [list, setList] = useState<BookmarkList | null>(null);
  const [items, setItems] = useState<ArtworkList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [saveTarget, setSaveTarget] = useState<number | null>(null);
  // 保存先を変えたあとに作品と件数を読み直すためのカウンタ
  const [_reload, setReload] = useState(0);
  const [editing, { open: openEdit, close: closeEdit }] = useDisclosure(false);
  const page = pageOf(params);
  const search = params.toString();

  useEffect(() => {
    const ctrl = new AbortController();
    const api = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String((page - 1) * PAGE_SIZE) });
    setLoading(true);
    Promise.all([fetchList(id, ctrl.signal), fetchListItems(id, api, ctrl.signal)])
      .then(([l, i]) => {
        setList(l);
        setItems(i);
        setError(null);
      })
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setError(`リストの取得に失敗しました: ${String(e)}`);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
  }, [id, page]);

  const changePage = (p: number) => {
    const next = new URLSearchParams(params);
    if (p === 1) next.delete('page');
    else next.set('page', String(p));
    setParams(next);
    window.scrollTo({ top: 0 });
  };

  const edit = async (values: ListFormValues) => {
    if (!list) return;
    setList(await updateList(list.id, values));
  };

  const remove = async () => {
    if (!list || !window.confirm(`リスト「${list.name}」を削除しますか？（作品自体は消えません）`)) return;
    try {
      await deleteList(list.id);
      navigate('/lists');
    } catch (e: unknown) {
      setError(`削除に失敗しました: ${String(e)}`);
    }
  };

  const closeSave = () => {
    setSaveTarget(null);
    setReload((n) => n + 1);
  };

  const totalPages = items ? Math.max(1, Math.ceil(items.total / PAGE_SIZE)) : 1;

  const content = () => {
    if (!list || !items)
      return error ? null : (
        <Center py='xl'>
          <Loader />
        </Center>
      );
    return (
      <>
        <Group justify='space-between' align='flex-start' wrap='nowrap'>
          <Stack gap='xs'>
            <Title order={2}>{list.name}</Title>
            <Text size='sm' c='dimmed'>
              {list.count.toLocaleString()} 件
            </Text>
            {list.description && <Text style={{ whiteSpace: 'pre-wrap' }}>{list.description}</Text>}
          </Stack>
          <Group gap='xs' wrap='nowrap'>
            <Button variant='default' leftSection={<IconPencil size={16} />} onClick={openEdit}>
              編集
            </Button>
            <Button variant='light' color='red' leftSection={<IconTrash size={16} />} onClick={remove}>
              削除
            </Button>
          </Group>
        </Group>
        {items.total === 0 ? (
          <Text c='dimmed'>このリストにはまだ作品がありません。</Text>
        ) : (
          <ArtworkGrid
            items={items.items}
            from={search ? `/lists/${id}?${search}` : `/lists/${id}`}
            loading={loading}
            onBookmarkClick={(item) => setSaveTarget(item.id)}
          />
        )}
        {items.total > PAGE_SIZE && (
          <Center>
            <Pagination total={totalPages} value={page} onChange={changePage} siblings={2} />
          </Center>
        )}
        <ListFormModal
          opened={editing}
          title='リストを編集'
          submitLabel='保存'
          initial={{ name: list.name, description: list.description }}
          onClose={closeEdit}
          onSubmit={edit}
        />
      </>
    );
  };

  return (
    <Container size='xl' py='md'>
      <Stack>
        <div>
          <Button component={Link} to='/lists' variant='subtle' leftSection={<IconArrowLeft size={16} />}>
            リスト一覧
          </Button>
        </div>
        {error && <Alert color='red'>{error}</Alert>}
        {content()}
      </Stack>
      {/* 閉じたら読み直す (このリストから外した作品を消すため) */}
      <SaveToListModal artId={saveTarget} onClose={closeSave} onBookmarkedChange={() => {}} />
    </Container>
  );
}
