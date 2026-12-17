import { Alert, Button, Group, Modal, Stack, Textarea, TextInput } from '@mantine/core';
import { type FormEvent, useEffect, useState } from 'react';

export type ListFormValues = { name: string; description: string };

type Props = {
  opened: boolean;
  title: string;
  submitLabel: string;
  initial: ListFormValues;
  onClose: () => void;
  onSubmit: (values: ListFormValues) => Promise<void>;
};

// リストの作成と名前・説明の編集で共用するフォーム
export const ListFormModal = ({ opened, title, submitLabel, initial, onClose, onSubmit }: Props) => {
  const [name, setName] = useState(initial.name);
  const [description, setDescription] = useState(initial.description);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // 開くたびに初期値へ戻す
  useEffect(() => {
    if (!opened) return;
    setName(initial.name);
    setDescription(initial.description);
    setError(null);
  }, [opened, initial.name, initial.description]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await onSubmit({ name: name.trim(), description: description.trim() });
      onClose();
    } catch (err: unknown) {
      setError(`保存に失敗しました: ${String(err)}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal opened={opened} onClose={onClose} title={title}>
      <form onSubmit={submit}>
        <Stack>
          {error && <Alert color='red'>{error}</Alert>}
          <TextInput
            label='名前'
            required
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.currentTarget.value)}
            data-autofocus
          />
          <Textarea
            label='説明'
            autosize
            minRows={3}
            maxLength={2000}
            value={description}
            onChange={(e) => setDescription(e.currentTarget.value)}
          />
          <Group justify='flex-end'>
            <Button variant='default' onClick={onClose}>
              キャンセル
            </Button>
            <Button type='submit' loading={busy} disabled={!name.trim()}>
              {submitLabel}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
};
