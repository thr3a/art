import {
  Alert,
  Button,
  Center,
  Checkbox,
  Group,
  Loader,
  Modal,
  ScrollArea,
  Stack,
  Text,
  TextInput
} from '@mantine/core';
import { IconPlus } from '@tabler/icons-react';
import { type FormEvent, useEffect, useState } from 'react';
import { type ArtworkListMembership, addToList, createList, fetchArtworkLists, removeFromList } from '../api';

type Props = {
  // 保存先を選ぶ作品。null なら閉じている
  artId: number | null;
  onClose: () => void;
  // どれかのリストに入っているかが変わったときに呼ぶ
  onBookmarkedChange: (artId: number, bookmarked: boolean) => void;
};

// YouTube の「再生リストに保存」のように、チェックした瞬間にリストへ追加・削除する
export const SaveToListModal = ({ artId, onClose, onBookmarkedChange }: Props) => {
  const [lists, setLists] = useState<ArtworkListMembership[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [newName, setNewName] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (artId === null) return;
    const ctrl = new AbortController();
    setLists(null);
    setError(null);
    setNewName('');
    fetchArtworkLists(artId, ctrl.signal)
      .then(setLists)
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setError(`リストの取得に失敗しました: ${String(e)}`);
      });
    return () => ctrl.abort();
  }, [artId]);

  const apply = (id: number, next: ArtworkListMembership[]) => {
    setLists(next);
    onBookmarkedChange(
      id,
      next.some((l) => l.contains)
    );
  };

  const toggle = async (listId: number, contains: boolean) => {
    if (artId === null || !lists) return;
    const before = lists;
    apply(
      artId,
      lists.map((l) => (l.id === listId ? { ...l, contains } : l))
    );
    try {
      await (contains ? addToList(listId, artId) : removeFromList(listId, artId));
    } catch (e: unknown) {
      apply(artId, before);
      setError(`保存に失敗しました: ${String(e)}`);
    }
  };

  const create = async (e: FormEvent) => {
    e.preventDefault();
    const name = newName.trim();
    if (artId === null || !lists || !name) return;
    setBusy(true);
    try {
      const created = await createList(name);
      await addToList(created.id, artId);
      apply(artId, [{ id: created.id, name: created.name, contains: true }, ...lists]);
      setNewName('');
    } catch (e: unknown) {
      setError(`リストの作成に失敗しました: ${String(e)}`);
    } finally {
      setBusy(false);
    }
  };

  const body = () => {
    if (!lists)
      return error ? null : (
        <Center py='md'>
          <Loader size='sm' />
        </Center>
      );
    if (lists.length === 0)
      return (
        <Text size='sm' c='dimmed'>
          リストがまだありません
        </Text>
      );
    return (
      <ScrollArea.Autosize mah={320}>
        <Stack gap='xs'>
          {lists.map((l) => (
            <Checkbox
              key={l.id}
              label={l.name}
              checked={l.contains}
              onChange={(ev) => toggle(l.id, ev.currentTarget.checked)}
            />
          ))}
        </Stack>
      </ScrollArea.Autosize>
    );
  };

  return (
    <Modal opened={artId !== null} onClose={onClose} title='リストに保存' size='sm'>
      <Stack>
        {error && <Alert color='red'>{error}</Alert>}
        {body()}
        <form onSubmit={create}>
          <Group gap='xs' align='flex-end' wrap='nowrap'>
            <TextInput
              flex={1}
              placeholder='新しいリストの名前'
              value={newName}
              maxLength={100}
              onChange={(ev) => setNewName(ev.currentTarget.value)}
              disabled={!lists}
            />
            <Button
              type='submit'
              leftSection={<IconPlus size={16} />}
              loading={busy}
              disabled={!lists || !newName.trim()}
            >
              作成
            </Button>
          </Group>
        </form>
      </Stack>
    </Modal>
  );
};
