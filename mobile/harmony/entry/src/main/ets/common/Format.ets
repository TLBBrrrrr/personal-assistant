/** 时间显示工具：按精度友好展示，避免假装精确到分钟。 */
export class Format {
  static eventTime(start: string | null, precision: string): string {
    if (!start) return '时间不详';
    const d = new Date(start);
    if (isNaN(d.getTime())) return '时间不详';
    const pad = (n: number) => (n < 10 ? '0' + n : '' + n);
    const md = `${d.getMonth() + 1}月${d.getDate()}日`;
    switch (precision) {
      case 'minute':
        return `${md} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
      case 'hour': {
        const h = d.getHours();
        const period = h < 5 ? '凌晨' : h < 9 ? '早上' : h < 12 ? '上午' : h < 14 ? '中午'
          : h < 18 ? '下午' : h < 23 ? '晚上' : '夜里';
        return `${md} ${period}`;
      }
      case 'day':
        return md;
      case 'week':
        return `${md} 那一周`;
      case 'month':
        return `${d.getFullYear()}年${d.getMonth() + 1}月`;
      case 'season': {
        const s = Math.floor(d.getMonth() / 3);
        return `${d.getFullYear()}年${['春', '夏', '秋', '冬'][s]}`;
      }
      case 'year':
        return `${d.getFullYear()}年`;
      default:
        return '时间不详';
    }
  }

  static shortTime(iso: string): string {
    const d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    const pad = (n: number) => (n < 10 ? '0' + n : '' + n);
    return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }
}
