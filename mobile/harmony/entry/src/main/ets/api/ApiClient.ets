import { http } from '@kit.NetworkKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { AppConfig } from '../common/AppConfig';
import { BootstrapData, ChatResult, SessionState, Poem, FeihuaLine, PoetryMeta, GarminSyncStatus } from '../model/Types';

/** 列表型响应统一包一层，避免直接对 JSON.parse 的 Object 做属性访问。 */
interface ItemsResponse<T> {
  items: T[];
}

/** 原生客户端登录响应体（带 X-Client: native 时后端会附带 token）。 */
interface LoginResult {
  ok: boolean;
  token?: string;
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

  /** 从一段 Cookie / Set-Cookie 文本里提取 pa_session，找不到返回空串。 */
  private static parseSessionFromText(text: string): string {
    const match = text.match(/pa_session=([^;,\s]+)/);
    return match !== null && match.length > 1 ? match[1] : '';
  }

  /** header['set-cookie'] 的值可能是 string，也可能是 string[]（鸿蒙会转成数组）。 */
  private static parseSessionFromHeaderValue(value: Object): string {
    const asStr = value as string;
    if (typeof asStr === 'string') {
      return ApiClient.parseSessionFromText(asStr);
    }
    const asArr = value as string[];
    if (Array.isArray(asArr)) {
      for (const item of asArr) {
        const token = ApiClient.parseSessionFromText(item);
        if (token.length > 0) {
          return token;
        }
      }
    }
    return '';
  }

  /**
   * 从响应里手动抓 pa_session。鸿蒙不像浏览器自动管理 Cookie。
   * 优先用官方 resp.cookies（原始 Cookie 字符串）；再兜底 resp.header 的 set-cookie，
   * 兼容 header 本身是 JSON 字符串或对象、set-cookie 是 string 或 string[] 的情况。
   */
  private static extractSession(resp: http.HttpResponse): void {
    const rawCookies = resp.cookies;
    if (typeof rawCookies === 'string' && rawCookies.length > 0) {
      const token = ApiClient.parseSessionFromText(rawCookies);
      if (token.length > 0) {
        AppConfig.setToken(token);
        return;
      }
    }

    const hdr = resp.header;
    let headerMap: Record<string, Object> = {};
    const hdrStr = hdr as string;
    if (typeof hdrStr === 'string') {
      try {
        headerMap = JSON.parse(hdrStr) as Record<string, Object>;
      } catch (_e) {
        headerMap = {};
      }
    } else if (hdr !== null && hdr !== undefined) {
      headerMap = hdr as Record<string, Object>;
    }

    const keys: string[] = ['set-cookie', 'Set-Cookie', 'set-cookie2', 'Set-Cookie2'];
    for (const key of keys) {
      const val = headerMap[key];
      if (val !== undefined && val !== null) {
        const token = ApiClient.parseSessionFromHeaderValue(val);
        if (token.length > 0) {
          AppConfig.setToken(token);
          return;
        }
      }
    }
  }

  private static cookieHeader(): string {
    return AppConfig.sessionToken.length > 0
      ? `pa_session=${AppConfig.sessionToken}`
      : '';
  }

  private static async request(path: string, method: http.RequestMethod, body?: string, extraHeader?: Record<string, string>): Promise<string> {
    const url = `${AppConfig.serverBase}/api${path}`;
    const req = http.createHttp();
    const header: Record<string, string> = {
      'Content-Type': 'application/json'
    };
    if (extraHeader !== undefined) {
      const keys = Object.keys(extraHeader);
      for (const k of keys) {
        header[k] = extraHeader[k];
      }
    }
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
      ApiClient.extractSession(resp);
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

  static async fetchSessionState(): Promise<SessionState> {
    const text = await ApiClient.request('/web/session', http.RequestMethod.GET);
    return JSON.parse(text) as SessionState;
  }

  static async checkSession(): Promise<boolean> {
    try {
      const data = await ApiClient.fetchSessionState();
      return data.authenticated === true;
    } catch (_e) {
      return false;
    }
  }

  static async login(username: string, password: string): Promise<void> {
    await ApiClient.authRequest('/web/login', username, password);
  }

  static async register(username: string, password: string): Promise<void> {
    await ApiClient.authRequest('/web/register', username, password);
  }

  private static async authRequest(path: string, username: string, password: string): Promise<void> {
    const text = await ApiClient.request(path, http.RequestMethod.POST,
      JSON.stringify({ username: username, password: password }),
      { 'X-Client': 'native' });
    const data = JSON.parse(text) as LoginResult;
    // 优先用响应体里的 token（原生客户端最可靠），extractSession 作为兜底
    if (data.token !== undefined && data.token.length > 0) {
      AppConfig.setToken(data.token);
    }
    if (AppConfig.sessionToken.length === 0) {
      throw new Error('登录未获取到会话凭证，请确认服务器已更新后重试');
    }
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

  // ---------- 佳明数据刷新 ----------
  static async triggerGarminSync(): Promise<void> {
    await ApiClient.request('/web/garmin/sync', http.RequestMethod.POST);
  }

  static async garminSyncStatus(): Promise<GarminSyncStatus> {
    return JSON.parse(await ApiClient.request('/web/garmin/sync/status', http.RequestMethod.GET)) as GarminSyncStatus;
  }
}
