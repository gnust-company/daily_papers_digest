// Mock registry of agent-made animations. In v2 these come from the paper
// object (`idea_animation` HTML + `animation_caption` markdown).

export interface IdeaAnimation {
  src: string;
  caption: string;
}

export const ANIMATIONS: Record<string, IdeaAnimation> = {
  '2611.34051': {
    src: '/animations/2611.34051.html',
    caption:
      'Mỗi bước, state được nhân với một ma trận chuyển rồi ghi thêm thông tin mới. Ở **GDN-2** (trái), hướng *đọc* và hướng *xoá* lệch nhau nên ma trận bị **xô lệch (shear)**: vòng tròn đơn vị bị kéo dài ra ngoài, và qua nhiều bước, độ lớn state tăng không kiểm soát. **Stable GDN-2** (phải) tách cổng xoá thành hai nửa căn bậc hai đặt lên cả hai phía, nên ma trận đối xứng và không bao giờ kéo dài vòng tròn; phần ghi dư được chặn bởi decay gate, nên độ lớn state chỉ tăng cỡ **√T**.',
  },
  '2611.29897': {
    src: '/animations/2611.29897.html',
    caption:
      'Chuyển động được sinh theo **từng cửa sổ**. Trong lúc khử nhiễu (các chấm rung), mọi bộ nhớ lịch sử bị **đóng băng**. Chỉ khi cửa sổ sạch được **chấp nhận**, hệ thống mới cập nhật **trạng thái Mamba** (kích thước cố định, không phình theo độ dài) và **ghi có cổng** một ô **PCM**, để attention của các cửa sổ sau đọc lại được lịch sử xa.',
  },
};
