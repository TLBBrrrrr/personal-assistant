import { http } from '@kit.NetworkKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { AppConfig } from '../common/AppConfig';
import { BootstrapData, ChatResult, SessionState, Poem, FeihuaLine, PoetryMeta } from '../model/Types';

/** 列表型响应统一包一层，避免直接对 JSON.parse 的 Object 做属性访问。 */
interface ItemsResponse<T> {
  items: T[];
}

/**
 * 后端 API 客户端。
 * - 所有请求统一加 /api 前缀（后端中间件会剥离）。
 * - WebAuth 的 pa_session Cookie 由本类手动管理：登录后从 Set-Cookie 提取，
 *   保存到 AppConfig，之后每次请求带 Cookie 头。
 */
export class ApiClient {
  private static makeSessionId(): string {
    return 'harmony-' + Date.now().toString() + '-' + Math.floor(Math.random() * 1e6).toString();
  }

  /** 从响应头里手动抓 pa_session。鸿蒙不像浏览器自动管理 Cookie。 */
  private static extractCookie(header: Record<string, string>): void {
    const raw = header['set-cookie'] ?? header['Set-Cookie'] ?? '';
    if (typeof raw === 'string' && raw.length > 0) {
      const match = raw.match(/pa_session=([^;]+)/);
      if (match && match.length > 1) {
        AppConfig.setToken(match[1]);
      }
    }
  }

  private static cookieHeader(): string {
    return AppConfig.sessionToken.length > 0
      ? `pa_session=${AppConfig.sessionToken}`
      : '';
  }

  private static async request(path: string, method: http.RequestMethod, body?: string): Promise<string> {
    const url = `${AppConfig.serverBase}/api${path}`;
    const req = http.createHttp();
    const header: Record<string, string> = {
      'Content-Type': 'application/json'
    };
    const cookie = ApiClient.cookieHeader();
    if (cookie.length > 0) {
      header['Cookie'] = cookie;
    }
    try {
      const resp = await req.request(url, {
        method: method,
        header: header,
        extraData: body,
        connectTimeout: 10000,
        readTimeout: 60000,
        expectDataType: http.HttpDataType.STRING
      });
      ApiClient.extractCookie(resp.header as Record<string, string>);
      const code = resp.responseCode;
      const text = typeof resp.result === 'string' ? resp.result : '';
      if (code < 200 || code >= 300) {
        throw new Error(`请求失败（${code}）：${text.slice(0, 200)}`);
      }
      return text;
    } finally {
      req.destroy();
    }
  }

  static async checkSession(): Promise<boolean> {
    try {
      const text = await ApiClient.request('/web/session', http.RequestMethod.GET);
      const data = JSON.parse(text) as SessionState;
      return data.authenticated === true;
    } catch (_e) {
      return false;
    }
  }

  static async login(username: string, password: string): Promise<void> {
    await ApiClient.request('/web/login', http.RequestMethod.POST,
      JSON.stringify({ username: username, password: password }));
  }

  static async logout(): Promise<void> {
    await ApiClient.request('/web/logout', http.RequestMethod.POST);
    AppConfig.setToken('');
  }

  static async fetchBootstrap(): Promise<BootstrapData> {
    const text = await ApiClient.request('/web/bootstrap', http.RequestMethod.GET);
    return JSON.parse(text) as BootstrapData;
  }

  static async chat(message: string, sessionId: string): Promise<ChatResult> {
    const text = await ApiClient.request('/web/chat', http.RequestMethod.POST,
      JSON.stringify({ message: message, session_id: sessionId }));
    return JSON.parse(text) as ChatResult;
  }

  // ---------- 诗词模块 ----------
  static async poetryDaily(): Promise<Poem> {
    return JSON.parse(await ApiClient.request('/web/poetry/daily', http.RequestMethod.GET)) as Poem;
  }

  static async poetrySearch(q: string, author: string, dynasty: string): Promise<Poem[]> {
    const params = `q=${encodeURIComponent(q)}&author=${encodeURIComponent(author)}&dynasty=${encodeURIComponent(dynasty)}`;
    const data = JSON.parse(await ApiClient.request(`/web/poetry/search?${params}`, http.RequestMethod.GET)) as ItemsResponse<Poem>;
    return data.items;
  }

  static async poetryFeihualing(char: string): Promise<FeihuaLine[]> {
    const data = JSON.parse(await ApiClient.request(`/web/poetry/feihualing?char=${encodeURIComponent(char)}`, http.RequestMethod.GET)) as ItemsResponse<FeihuaLine>;
    return data.items;
  }

  static async poetryFavorites(): Promise<Poem[]> {
    const data = JSON.parse(await ApiClient.request('/web/poetry/favorites', http.RequestMethod.GET)) as ItemsResponse<Poem>;
    return data.items;
  }

  static async poetryMeta(): Promise<PoetryMeta> {
    return JSON.parse(await ApiClient.request('/web/poetry/meta', http.RequestMethod.GET)) as PoetryMeta;
  }

  static async poetryFavorite(id: string): Promise<void> {
    await ApiClient.request(`/web/poetry/${encodeURIComponent(id)}/favorite`, http.RequestMethod.POST);
  }

  static async poetryUnfavorite(id: string): Promise<void> {
    await ApiClient.request(`/web/poetry/${encodeURIComponent(id)}/favorite`, http.RequestMethod.DELETE);
  }
}
