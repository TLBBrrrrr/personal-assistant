import { ApiClient } from '../api/ApiClient';
import { LoginPage } from './LoginPage';
import { ChatPage } from './ChatPage';

/** 应用入口：启动时探测登录态，未登录显示登录页，否则进入对话。 */
@Entry
@Component
struct Index {
  @State private authed: boolean = false;
  @State private checking: boolean = true;

  aboutToAppear(): void {
    ApiClient.checkSession().then((ok: boolean) => {
      this.authed = ok;
      this.checking = false;
    });
  }

  build() {
    Column() {
      if (this.checking) {
        Column() {
          LoadingProgress().width(40).height(40)
          Text('正在连接…').fontSize(14).fontColor('#888').margin({ top: 12 })
        }
        .width('100%').height('100%')
        .justifyContent(FlexAlign.Center)
      } else if (this.authed) {
        ChatPage({ onLogout: () => { this.authed = false; } })
      } else {
        LoginPage({ onLogin: () => { this.authed = true; } })
      }
    }
    .width('100%').height('100%')
  }
}
