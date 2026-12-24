import { ApiClient } from '../api/ApiClient';
import { BootstrapData, EventItem } from '../model/Types';
import { Format } from '../common/Format';

/** 事件档案页：时间线浏览，复用 /web/bootstrap 的 events。 */
@Component
export struct EventsPage {
  @State private events: EventItem[] = [];
  @State private loading: boolean = true;
  @State private error: string = '';

  aboutToAppear(): void {
    this.load();
  }

  private async load(): Promise<void> {
    this.loading = true;
    this.error = '';
    try {
      const data: BootstrapData = await ApiClient.fetchBootstrap();
      this.events = data.events;
    } catch (e) {
      const err = e as Error;
      this.error = err.message ?? '加载失败';
    } finally {
      this.loading = false;
    }
  }

  @Builder
  private eventCard(e: EventItem): void {
    Column() {
      Row() {
        Text(e.title).fontSize(16).fontWeight(FontWeight.Medium).fontColor('#222')
          .layoutWeight(1).maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis })
        Text(Format.eventTime(e.occurred_start, e.occurred_precision))
          .fontSize(11).fontColor('#999').margin({ left: 8 })
      }
      .width('100%')

      if (e.content.length > 0) {
        Text(e.content).fontSize(13).fontColor('#555').margin({ top: 8 })
          .maxLines(3).textOverflow({ overflow: TextOverflow.Ellipsis })
      }

      if (e.tags.length > 0) {
        Row() {
          ForEach(e.tags.slice(0, 4), (tag: string) => {
            Text(tag).fontSize(11).fontColor('#3b6fd0')
              .padding({ left: 8, right: 8, top: 3, bottom: 3 })
              .backgroundColor('#eaf1fd').borderRadius(10).margin({ right: 6 })
          }, (tag: string) => tag)
        }
        .margin({ top: 10 })
      }
    }
    .width('100%').padding(14)
    .backgroundColor('#fff').borderRadius(12)
    .margin({ bottom: 12 })
    .alignItems(HorizontalAlign.Start)
  }

  build() {
    Column() {
      Row() {
        Text('事件档案').fontSize(18).fontWeight(FontWeight.Medium)
        Blank()
        Text(`${this.events.length} 条`).fontSize(13).fontColor('#999')
      }
      .width('100%').height(52).padding({ left: 16, right: 16 })
      .backgroundColor('#fff')

      if (this.loading) {
        Column() {
          LoadingProgress().width(36).height(36)
        }
        .width('100%').layoutWeight(1).justifyContent(FlexAlign.Center)
      } else if (this.error.length > 0) {
        Column() {
          Text(this.error).fontSize(14).fontColor('#d33')
          Button('重试').margin({ top: 12 }).onClick(() => { this.load(); })
        }
        .width('100%').layoutWeight(1).justifyContent(FlexAlign.Center)
      } else {
        List() {
          ForEach(this.events, (e: EventItem) => {
            ListItem() { this.eventCard(e) }
          }, (e: EventItem) => e.id)
        }
        .width('100%').layoutWeight(1)
        .padding({ left: 12, right: 12, top: 12 })
        .backgroundColor('#f7f8fa')
      }
    }
    .width('100%').height('100%')
  }
}
