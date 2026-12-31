import { Group, Paper, Progress, Stack, Text } from '@mantine/core';
import type { Fame, FameScore } from '../api';

// backend/src/wikiart/fame.py の QUESTION の criteria と同じ順
const LEVELS: { key: 'p0' | 'p1' | 'p2'; label: string }[] = [
  { key: 'p0', label: 'ほとんど知られていない' },
  { key: 'p1', label: '美術好きは知っている' },
  { key: 'p2', label: '世界中の誰もが知っている' }
];

// 桁が縦に揃うよう数字の幅をそろえる
const NUMERIC = { fontVariantNumeric: 'tabular-nums' };

const Breakdown = ({ label, value }: { label: string; value: FameScore }) => (
  <Stack gap={6}>
    <Group justify='space-between'>
      <Text size='sm' fw='bold'>
        {label}
      </Text>
      <Text size='sm' fw='bold' style={NUMERIC}>
        {value.score.toFixed(4)}
      </Text>
    </Group>
    {LEVELS.map((level) => (
      <Group key={level.key} gap='xs' wrap='nowrap'>
        <Text size='sm' w={172} style={{ flexShrink: 0 }}>
          {level.label}
        </Text>
        <Progress value={value[level.key] * 100} size={12} flex={1} aria-label={`${label}: ${level.label}`} />
        <Text size='sm' w={52} ta='right' style={NUMERIC}>
          {value[level.key].toFixed(4)}
        </Text>
      </Group>
    ))}
  </Stack>
);

type Props = { fame: Fame | null };

// 判断 AI が付けた知名度 (0〜2) と、3 段階それぞれの確率
export const FameBreakdown = ({ fame }: Props) => (
  <Paper withBorder p='sm'>
    {fame ? (
      <Stack gap='md'>
        <Breakdown label='知名度' value={fame.withinfo} />
        <Breakdown label='知名度（画像のみ）' value={fame.image_only} />
      </Stack>
    ) : (
      <Group justify='space-between'>
        <Text size='sm' fw='bold'>
          知名度
        </Text>
        <Text size='sm' c='dimmed'>
          未判定
        </Text>
      </Group>
    )}
  </Paper>
);
