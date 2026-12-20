import { ApiClient } from '../api/ApiClient';
import { AppConfig } from '../common/AppConfig';

/** 登录页：账号密码 + 服务器地址（可改）。 */
@Component
export struct LoginPage {
  @State private username: string = '';
  @State private password: string = '';
  @State private serverBase: string = AppConfig.serverBase;
  @State private busy: boolean = false;
  @State private error: string = '';
  @State private showServer: boolean = false;
  onLogin: () => void = () => {};

  private async doLogin(): Promise<void> {
    if (this.username.length === 0 || this.password.length === 0) {
      this.error = '请输入账号和密码';
      return;
    }
    this.busy = true;
    this.error = '';
    try {
      AppConfig.setBase(this.serverBase);
      await ApiClient.login(this.username, this.password);
      this.onLogin();
    } catch (e) {
      const err = e as Error;
      this.error = err.message ?? '登录失败';
    } finally {
      this.busy = false;
    }
  }

  build() {
    Column() {
      Column() {
        Text('个人助理').fontSize(28).fontWeight(FontWeight.Bold).fontColor('#1a1a1a')
        Text('记录与对话，随时随地').fontSize(14).fontColor('#888').margin({ top: 8 })
      }
      .margin({ top: 90, bottom: 40 })

      TextInput({ placeholder: '账号', text: this.username })
        .onChange((v: string) => { this.username = v; })
        .width('100%').height(48).fontSize(16)
        .margin({ bottom: 16 })

      TextInput({ placeholder: '密码', text: this.password })
        .type(InputType.Password)
        .onChange((v: string) => { this.password = v; })
        .width('100%').height(48).fontSize(16)
        .margin({ bottom: 16 })

      if (this.error.length > 0) {
        Text(this.error).fontSize(13).fontColor('#d33').width('100%').margin({ bottom: 16 })
      }

      Button(this.busy ? '登录中…' : '登录')
        .width('100%').height(48).fontSize(16)
        .enabled(!this.busy)
        .onClick(() => { this.doLogin(); })
        .margin({ bottom: 24 })

      Text('服务器设置')
        .fontSize(13).fontColor('#3b6fd0')
        .onClick(() => { this.showServer = !this.showServer; })

      if (this.showServer) {
        TextInput({ placeholder: 'http://IP:8765', text: this.serverBase })
          .onChange((v: string) => { this.serverBase = v; })
          .width('100%').height(44).fontSize(13).margin({ top: 12 })
        Text('开发期为明文 HTTP；正式使用建议改成 https 域名。')
          .fontSize(11).fontColor('#999').width('100%').margin({ top: 8 })
      }
    }
    .width('100%').height('100%')
    .padding({ left: 28, right: 28 })
    .justifyContent(FlexAlign.Start)
    .backgroundColor('#f7f8fa')
  }
}
