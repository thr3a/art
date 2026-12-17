import { IconBookmark, IconBookmarkFilled } from '@tabler/icons-react';

// どれかのリストに保存済みなら塗りつぶしのしおりにする
export const BookmarkIcon = ({ bookmarked, size = 18 }: { bookmarked: boolean; size?: number }) =>
  bookmarked ? <IconBookmarkFilled size={size} /> : <IconBookmark size={size} />;
