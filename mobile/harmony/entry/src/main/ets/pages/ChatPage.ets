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
  @State private garminSyncing: boolean = false;
  @State private garminToast: string = '';
  @State private isOwner: boolean = false;
  private sessionId: string = 'harmony-' + Date.now().toString();
  private toastTimer: number = -1;
  private syncAlive: boolean = true;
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

  private flashGarminToast(text: string): void {
    this.garminToast = text;
    if (this.toastTimer !== -1) {
      clearTimeout(this.toastTimer);
    }
    this.toastTimer = setTimeout(() => {
      this.garminToast = '';
    }, 6000);
  }

  /** 手动触发一次佳明后台同步，轮询结果并刷新档案/概览（前台不做定时调度）。 */
  private async handleGarminSync(): Promise<void> {
    if (this.garminSyncing) return;
    this.garminSyncing = true;
    try {
      await ApiClient.triggerGarminSync();
      for (let i = 0; i < 90 && this.syncAlive; i++) {
        await new Promise<void>((resolve) => setTimeout(resolve, 2000));
        const status = await ApiClient.garminSyncStatus();
        if (!status.running) {
          this.flashGarminToast(
            status.last_error !== null
              ? `同步完成（部分失败）：${status.last_error}`
              : (status.last_summary.length > 0 ? status.last_summary : '佳明数据已刷新')
          );
          return;
        }
      }
      if (this.syncAlive) {
        this.flashGarminToast('同步仍在后台进行，稍后重试');
      }
    } catch (e) {
      const err = e as Error;
      this.flashGarminToast(err.message ?? '触发刷新失败');
    } finally {
      this.garminSyncing = false;
    }
  }

  aboutToAppear(): void {
    ApiClient.fetchSessionState()
      .then((s) => { this.isOwner = s.is_owner === true; })
      .catch(() => { this.isOwner = false; });
  }

  aboutToDisappear(): void {
    this.syncAlive = false;
    if (this.toastTimer !== -1) {
      clearTimeout(this.toastTimer);
    }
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
          if (this.isOwner) {
            Text(this.garminSyncing ? '同步中…' : '刷新佳明')
              .fontSize(13).fontColor('#3b6fd0')
              .enabled(!this.garminSyncing)
              .onClick(() => { this.handleGarminSync(); })
              .margin({ right: 16 })
          }
          Text('退出').fontSize(14).fontColor('#888')
            .onClick(() => { this.doLogout(); })
        }
        .width('100%').height(52).padding({ left: 16, right: 16 })
        .backgroundColor('#fff')

        if (this.garminToast.length > 0) {
          Text(this.garminToast)
            .fontSize(12).fontColor('#fff')
            .padding({ left: 14, right: 14, top: 8, bottom: 8 })
            .width('100%').backgroundColor('#333')
        }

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
