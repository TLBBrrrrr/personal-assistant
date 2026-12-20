import { preferences } from '@kit.ArkData';
import { common } from '@kit.AbilityKit';

/**
 * 全局配置与轻量持久化。
 * - serverBase：后端地址。开发期用明文 HTTP；切 HTTPS 时只改这里。
 * - sessionToken：WebAuth 下发的 pa_session，原生 App 需手动保存并在每次请求带上。
 */
export class AppConfig {
  // 开发期明文 HTTP。正式上线改成 https://你的域名 即可，无需改其他代码。
  static serverBase: string = 'http://137.74.174.80:8765';
  static sessionToken: string = '';

  private static pref: preferences.Preferences | null = null;
  private static readonly PREF_NAME = 'pa_config';
  private static readonly KEY_TOKEN = 'pa_session';
  private static readonly KEY_BASE = 'server_base';

  static init(context: common.Context): void {
    AppConfig.pref = preferences.getPreferencesSync(context, { name: AppConfig.PREF_NAME });
    AppConfig.sessionToken = AppConfig.pref.getSync(AppConfig.KEY_TOKEN, '') as string;
    const savedBase = AppConfig.pref.getSync(AppConfig.KEY_BASE, '') as string;
    if (savedBase.length > 0) {
      AppConfig.serverBase = savedBase;
    }
  }

  static setToken(token: string): void {
    AppConfig.sessionToken = token;
    AppConfig.pref?.putSync(AppConfig.KEY_TOKEN, token);
    AppConfig.pref?.flushSync();
  }

  static setBase(base: string): void {
    AppConfig.serverBase = base.replace(/\/$/, '');
    AppConfig.pref?.putSync(AppConfig.KEY_BASE, AppConfig.serverBase);
    AppConfig.pref?.flushSync();
  }
}
