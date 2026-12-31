import { Button, Stack, Text } from '@mantine/core';
import { useOs } from '@mantine/hooks';
import { IconMessageCircle } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { type ArtworkDetail, artistLabel, imageUrl } from '../api';

// PNG にすると容量が膨らむので、コピーする画像は長辺をこの大きさまで縮める
const COPY_MAX_EDGE = 2000;

const buildPrompt = (art: ArtworkDetail): string =>
  [
    'この絵について、見どころ・技法・時代背景を解説してください。',
    '',
    `作品名: ${art.title ?? '(無題)'}`,
    `作者: ${artistLabel(art.artist_name)}`,
    `制作年: ${art.year_as_string ?? '不明'}`
  ].join('\n');

// クリップボードに確実に書けるのは PNG だけなので変換する
const toPng = async (blob: Blob): Promise<Blob> => {
  const bitmap = await createImageBitmap(blob);
  const scale = Math.min(1, COPY_MAX_EDGE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  canvas.getContext('2d')?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return new Promise((resolve, reject) => {
    canvas.toBlob((png) => (png ? resolve(png) : reject(new Error('PNG に変換できませんでした'))), 'image/png');
  });
};

const share = async (blob: Blob, prompt: string): Promise<string | null> => {
  const file = new File([blob], `artwork.${blob.type.split('/')[1]}`, { type: blob.type });
  const data = { files: [file], text: prompt };
  if (!navigator.canShare?.(data)) throw new Error('このブラウザでは画像を共有できません');
  await navigator.share(data);
  return null;
};

const copyAndOpen = async (blob: Blob, prompt: string): Promise<string | null> => {
  if (!navigator.clipboard?.write) throw new Error('画像のコピーには HTTPS か localhost での表示が必要です');
  // Safari はクリック直後に write を呼ばないと拒否するので、変換は Promise のまま渡す
  await navigator.clipboard.write([new ClipboardItem({ 'image/png': toPng(blob) })]);
  window.location.href = `claude://claude.ai/new?q=${encodeURIComponent(prompt)}`;
  return '画像をコピーしました。Claude の入力欄に貼り付けてください';
};

// スマホは共有シートに画像を渡し、PC は画像をコピーしてから Claude アプリを開く
// (claude:// のリンクでは画像を渡せないため)
export const AskClaude = ({ art }: { art: ArtworkDetail }) => {
  const os = useOs();
  const [blob, setBlob] = useState<Blob | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // 押してから取得すると、共有シートを開ける制限時間 (クリックから数秒) を過ぎることがあるので先に取っておく
  useEffect(() => {
    const ctrl = new AbortController();
    setBlob(null);
    setMessage(null);
    setError(null);
    fetch(imageUrl(art.id), { signal: ctrl.signal })
      .then((res) => {
        if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
        return res.blob();
      })
      .then(setBlob)
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setError(`画像の取得に失敗しました: ${String(e)}`);
      });
    return () => ctrl.abort();
  }, [art.id]);

  const ask = () => {
    if (!blob) return;
    setMessage(null);
    setError(null);
    const run = os === 'ios' || os === 'android' ? share : copyAndOpen;
    run(blob, buildPrompt(art))
      .then(setMessage)
      .catch((e: unknown) => {
        // 共有シートを閉じただけのときはエラーにしない
        if (e instanceof DOMException && e.name === 'AbortError') return;
        setError(`Claude に渡せませんでした: ${String(e)}`);
      });
  };

  return (
    <Stack gap='xs' align='flex-start'>
      <Button
        variant='default'
        leftSection={<IconMessageCircle size={16} />}
        loading={!blob && !error}
        disabled={!blob}
        onClick={ask}
      >
        Claude に聞く
      </Button>
      {message && (
        <Text size='sm' c='dimmed'>
          {message}
        </Text>
      )}
      {error && (
        <Text size='sm' c='red'>
          {error}
        </Text>
      )}
    </Stack>
  );
};
