import type { BoardEntry, RunRow } from '../../api';

export const ENTRY_LABEL: Record<BoardEntry['status'], [string, string]> = {
  accepted: ['Đã biên mục', 'ok'],
  queued: ['Đang xử lý', 'info'],
  candidate: ['Chờ lượt', 'idle'],
  repeat: ['Lặp lại · cập nhật upvote', 'idle'],
  rejected: ['Bị loại', 'bad'],
  failed: ['Lỗi', 'warn'],
};

export const RUN_LABEL: Record<RunRow['status'], [string, string]> = {
  running: ['Đang chạy', 'info'],
  done: ['Xong', 'ok'],
  error: ['Lỗi lấy dữ liệu', 'bad'],
};

export const TRIGGER_LABEL: Record<RunRow['trigger'], string> = {
  schedule: 'Theo lịch',
  catch_up: 'Chạy bù tự động',
  backfill: 'Chạy lại thủ công',
  manual: 'Thủ công',
};

export const JOB_LABEL: Record<string, [string, string]> = {
  queued: ['Chờ worker', 'idle'],
  running: ['Đang chạy', 'info'],
  done: ['Xong', 'ok'],
  rejected: ['Agent từ chối', 'bad'],
  failed: ['Lỗi', 'warn'],
  cancelled: ['Đã huỷ', 'idle'],
};
