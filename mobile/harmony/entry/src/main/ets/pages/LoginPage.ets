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
  @State private mode: string = 'login'; // 'login' | 'register'
  onLogin: () => void = () => {};

  private async doLogin(): Promise<void> {
    if (this.username.length === 0 || this.password.length === 0) {
      this.error = '请输入账号和密码';
      return;
    }
    if (this.mode === 'register' && this.password.length < 6) {
      this.error = '密码至少 6 位';
      return;
    }
    this.busy = true;
    this.error = '';
    try {
      AppConfig.setBase(this.serverBase);
      if (this.mode === 'register') {
        await ApiClient.register(this.username, this.password);
      } else {
        await ApiClient.login(this.username, this.password);
      }
      this.onLogin();
    } catch (e) {
      const err = e as Error;
      this.error = err.message ?? (this.mode === 'register' ? '注册失败' : '登录失败');
    } finally {
      this.busy = false;
    }
  }

  build() {
    Column() {
      Column() {
        Text('个人助理').fontSize(28).fontWeight(FontWeight.Bold).fontColor('#1a1a1a')
        Text('记录与对话，每人数据独立').fontSize(14).fontColor('#888').margin({ top: 8 })
      }
      .margin({ top: 90, bottom: 32 })

      Row() {
        Text('登录')
          .fontSize(14).fontWeight(this.mode === 'login' ? FontWeight.Bold : FontWeight.Normal)
          .fontColor(this.mode === 'login' ? '#3b6fd0' : '#999')
          .layoutWeight(1).textAlign(TextAlign.Center)
          .padding({ top: 10, bottom: 10 })
          .backgroundColor(this.mode === 'login' ? '#eaf1ff' : Color.Transparent)
          .borderRadius(10)
          .onClick(() => { this.mode = 'login'; this.error = ''; })
        Text('注册')
          .fontSize(14).fontWeight(this.mode === 'register' ? FontWeight.Bold : FontWeight.Normal)
          .fontColor(this.mode === 'register' ? '#3b6fd0' : '#999')
          .layoutWeight(1).textAlign(TextAlign.Center)
          .padding({ top: 10, bottom: 10 })
          .backgroundColor(this.mode === 'register' ? '#eaf1ff' : Color.Transparent)
          .borderRadius(10)
          .onClick(() => { this.mode = 'register'; this.error = ''; })
      }
      .width('100%').backgroundColor('#eef0f4').borderRadius(12).padding(3)
      .margin({ bottom: 20 })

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

      Button(this.busy
        ? (this.mode === 'register' ? '注册中…' : '登录中…')
        : (this.mode === 'register' ? '注册并进入' : '登录'))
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
