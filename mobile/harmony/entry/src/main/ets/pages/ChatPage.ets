import { ApiClient } from '../api/ApiClient';
import { ChatMessage } from '../model/Types';
import { Format } from '../common/Format';
import { EventsPage } from './EventsPage';
import { PoetryPage } from './PoetryPage';

/** 对话页：发送消息 + 消息列表，底部切换到事件档案。 */
@Component
export struct ChatPage {
  @State private messages: ChatMessage[] = [];
  @State private input: string = '';
  @State private busy: boolean = false;
  @State private tab: number = 0;
  @State private error: string = '';
  private sessionId: string = 'harmony-' + Date.now().toString();
  onLogout: () => void = () => {};

  private async send(): Promise<void> {
    const text = this.input.trim();
    if (text.length === 0 || this.busy) return;
    this.input = '';
    this.error = '';
    this.messages.push({
      id: 'u-' + Date.now().toString(),
      role: 'user', content: text, created_at: new Date().toISOString()
    });
    this.busy = true;
    try {
      const result = await ApiClient.chat(text, this.sessionId);
      this.sessionId = result.session_id;
      this.messages.push({
        id: 'a-' + Date.now().toString(),
        role: 'assistant', content: result.reply, created_at: new Date().toISOString()
      });
    } catch (e) {
      const err = e as Error;
      this.error = err.message ?? '发送失败';
    } finally {
      this.busy = false;
    }
  }

  private async doLogout(): Promise<void> {
    try { await ApiClient.logout(); } catch (_e) { /* 忽略登出网络错误 */ }
    this.onLogout();
  }

  @Builder
  private messageBubble(msg: ChatMessage): void {
    Row() {
      if (msg.role === 'assistant') {
        Column() {
          Text(msg.content).fontSize(15).fontColor('#222')
          Text(Format.shortTime(msg.created_at)).fontSize(10).fontColor('#aaa').margin({ top: 6 })
        }
        .padding(12).backgroundColor('#fff').borderRadius(12)
        .constraintSize({ maxWidth: '82%' })
        .alignItems(HorizontalAlign.Start)
        Blank()
      } else {
        Blank()
        Column() {
          Text(msg.content).fontSize(15).fontColor('#fff')
          Text(Format.shortTime(msg.created_at)).fontSize(10).fontColor('#cfe0ff').margin({ top: 6 })
        }
        .padding(12).backgroundColor('#3b6fd0').borderRadius(12)
        .constraintSize({ maxWidth: '82%' })
        .alignItems(HorizontalAlign.End)
      }
    }
    .width('100%').padding({ left: 12, right: 12, top: 6, bottom: 6 })
    .alignItems(VerticalAlign.Top)
  }

  build() {
    Column() {
      if (this.tab === 0) {
        Row() {
          Text('对话').fontSize(18).fontWeight(FontWeight.Medium)
          Blank()
          Text('退出').fontSize(14).fontColor('#888')
            .onClick(() => { this.doLogout(); })
        }
        .width('100%').height(52).padding({ left: 16, right: 16 })
        .backgroundColor('#fff')

        List() {
          ForEach(this.messages, (msg: ChatMessage) => {
            ListItem() { this.messageBubble(msg) }
          }, (msg: ChatMessage) => msg.id)
        }
        .width('100%').layoutWeight(1)
        .backgroundColor('#f7f8fa')
        .onAppear(() => {})

        if (this.error.length > 0) {
          Text(this.error).fontSize(12).fontColor('#d33').padding({ left: 16, bottom: 4 })
        }

        Row() {
          TextInput({ placeholder: '说点什么…', text: this.input })
            .onChange((v: string) => { this.input = v; })
            .layoutWeight(1).height(44).fontSize(15)
            .onSubmit(() => { this.send(); })
          Button('发送').height(44).fontSize(14).enabled(!this.busy)
            .margin({ left: 8 }).onClick(() => { this.send(); })
        }
        .width('100%').padding({ left: 12, right: 12, top: 8, bottom: 8 })
        .backgroundColor('#fff')
      } else if (this.tab === 1) {
        EventsPage()
      } else {
        PoetryPage()
      }

      Row() {
        Column() {
          Text('对话').fontSize(this.tab === 0 ? 14 : 13)
            .fontWeight(this.tab === 0 ? FontWeight.Medium : FontWeight.Normal)
            .fontColor(this.tab === 0 ? '#3b6fd0' : '#999')
        }
        .layoutWeight(1).height('100%').justifyContent(FlexAlign.Center)
        .onClick(() => { this.tab = 0; })
        Column() {
          Text('档案').fontSize(this.tab === 1 ? 14 : 13)
            .fontWeight(this.tab === 1 ? FontWeight.Medium : FontWeight.Normal)
            .fontColor(this.tab === 1 ? '#3b6fd0' : '#999')
        }
        .layoutWeight(1).height('100%').justifyContent(FlexAlign.Center)
        .onClick(() => { this.tab = 1; })
        Column() {
          Text('诗词').fontSize(this.tab === 2 ? 14 : 13)
            .fontWeight(this.tab === 2 ? FontWeight.Medium : FontWeight.Normal)
            .fontColor(this.tab === 2 ? '#3b6fd0' : '#999')
        }
        .layoutWeight(1).height('100%').justifyContent(FlexAlign.Center)
        .onClick(() => { this.tab = 2; })
      }
      .width('100%').height(56).backgroundColor('#fff')
      .border({ width: { top: 1 }, color: '#eee' })
    }
    .width('100%').height('100%')
  }
}
