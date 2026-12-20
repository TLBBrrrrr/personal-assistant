import { ApiClient } from '../api/ApiClient';
import { Poem, FeihuaLine } from '../model/Types';

/** 诗词页：每日一首、检索、飞花令、收藏。*/
@Component
export struct PoetryPage {
  @State private tab: number = 0;           // 0每日 1检索 2飞花令 3收藏
  @State private daily: Poem | null = null;
  @State private keyword: string = '';
  @State private results: Poem[] = [];
  @State private feiChar: string = '';
  @State private feiResults: FeihuaLine[] = [];
  @State private favorites: Poem[] = [];
  @State private loading: boolean = false;
  @State private error: string = '';
  @State private showDetail: boolean = false;

  aboutToAppear(): void {
    this.loadDaily();
  }

  private async loadDaily(): Promise<void> {
    this.loading = true;
    this.error = '';
    try {
      this.daily = await ApiClient.poetryDaily();
    } catch (e) {
      this.error = (e as Error).message ?? '加载失败';
    } finally {
      this.loading = false;
    }
  }

  private async doSearch(): Promise<void> {
    if (this.keyword.trim().length === 0) return;
    this.loading = true;
    this.error = '';
    try {
      this.results = await ApiClient.poetrySearch(this.keyword.trim(), '', '');
    } catch (e) {
      this.error = (e as Error).message ?? '检索失败';
    } finally {
      this.loading = false;
    }
  }

  private async doFeihua(): Promise<void> {
    const ch = this.feiChar.trim().slice(0, 1);
    if (ch.length === 0) return;
    this.loading = true;
    this.error = '';
    try {
      this.feiResults = await ApiClient.poetryFeihualing(ch);
    } catch (e) {
      this.error = (e as Error).message ?? '飞花令失败';
    } finally {
      this.loading = false;
    }
  }

  private async loadFavorites(): Promise<void> {
    this.loading = true;
    this.error = '';
    try {
      this.favorites = await ApiClient.poetryFavorites();
    } catch (e) {
      this.error = (e as Error).message ?? '加载失败';
    } finally {
      this.loading = false;
    }
  }

  private switchTab(t: number): void {
    this.tab = t;
    this.error = '';
    if (t === 3) this.loadFavorites();
  }

  private async toggleFav(poem: Poem): Promise<void> {
    try {
      if (poem.favorited) {
        await ApiClient.poetryUnfavorite(poem.id);
        poem.favorited = false;
        if (this.tab === 3) {
          this.favorites = this.favorites.filter(p => p.id !== poem.id);
        }
      } else {
        await ApiClient.poetryFavorite(poem.id);
        poem.favorited = true;
      }
    } catch (e) {
      this.error = (e as Error).message ?? '操作失败';
    }
  }

  @Builder
  private poemCard(p: Poem): void {
    Column() {
      Row() {
        Column() {
          Text(p.title).fontSize(15).fontWeight(FontWeight.Medium).fontColor('#222')
          Text(`${p.dynasty} · ${p.author}`).fontSize(11).fontColor('#999').margin({ top: 3 })
        }
        .layoutWeight(1).alignItems(HorizontalAlign.Start)
        Text(p.favorited ? '★' : '☆').fontSize(20).fontColor(p.favorited ? '#f5a623' : '#bbb')
          .onClick(() => { this.toggleFav(p); })
      }
      .width('100%')
      Text(p.content).fontSize(13).fontColor('#555').margin({ top: 10 }).lineHeight(22)
    }
    .width('100%').padding(14).backgroundColor('#fff').borderRadius(12).margin({ bottom: 12 })
    .alignItems(HorizontalAlign.Start)
  }

  build() {
    Column() {
      if (this.error.length > 0) {
        Text(this.error).fontSize(12).fontColor('#d33').padding({ left: 16, bottom: 6 })
      }

      // 内容区
      if (this.tab === 0) {
        this.dailyView()
      } else if (this.tab === 1) {
        this.searchView()
      } else if (this.tab === 2) {
        this.feihuaView()
      } else {
        this.favoritesView()
      }

      // 底部子导航
      Row() {
        ForEach(['每日', '检索', '飞花令', '收藏'], (label: string, index: number) => {
          Text(label)
            .fontSize(this.tab === index ? 13 : 12)
            .fontWeight(this.tab === index ? FontWeight.Medium : FontWeight.Normal)
            .fontColor(this.tab === index ? '#3b6fd0' : '#999')
            .layoutWeight(1).textAlign(TextAlign.Center)
            .onClick(() => { this.switchTab(index); })
        }, (label: string) => label)
      }
      .width('100%').height(48).backgroundColor('#fff')
      .border({ width: { top: 1 }, color: '#eee' })
    }
    .width('100%').height('100%')
  }

  @Builder
  dailyView(): void {
    Scroll() {
      Column() {
        if (this.loading && !this.daily) {
          Text('加载中…').fontSize(13).fontColor('#999').padding(40)
        } else if (this.daily) {
          Column() {
            Row() {
              Text('今日诗词').fontSize(11).fontColor('#3b6fd0')
                .padding({ left: 10, right: 10, top: 4, bottom: 4 })
                .backgroundColor('#eaf1fd').borderRadius(10)
              Blank()
              Text(this.daily.favorited ? '★' : '☆').fontSize(22)
                .fontColor(this.daily.favorited ? '#f5a623' : '#bbb')
                .onClick(() => { this.toggleFav(this.daily!); })
            }
            .width('100%')
            Text(this.daily.title).fontSize(22).fontWeight(FontWeight.Bold).fontColor('#222').margin({ top: 16 })
            Text(`${this.daily.dynasty} · ${this.daily.author}`).fontSize(12).fontColor('#999').margin({ top: 5 })
            Text(this.daily.content).fontSize(17).fontColor('#333').lineHeight(34).margin({ top: 20 })

            Row() {
              ForEach(this.daily.tags, (tag: string) => {
                Text(tag).fontSize(11).fontColor('#3b6fd0')
                  .padding({ left: 8, right: 8, top: 3, bottom: 3 })
                  .backgroundColor('#eaf1fd').borderRadius(10).margin({ right: 6 })
              }, (tag: string) => tag)
            }
            .margin({ top: 14 })

            Text(this.showDetail ? '收起译文与赏析' : '查看译文与赏析')
              .fontSize(13).fontColor('#3b6fd0').margin({ top: 24 })
              .onClick(() => { this.showDetail = !this.showDetail; })
            if (this.showDetail) {
              Text(`译文：${this.daily.translation}`).fontSize(13).fontColor('#555').lineHeight(22).margin({ top: 12 })
              Text(`赏析：${this.daily.appreciation}`).fontSize(13).fontColor('#555').lineHeight(22).margin({ top: 12 })
            }
          }
          .width('100%').padding(20).backgroundColor('#fff').borderRadius(16)
          .alignItems(HorizontalAlign.Start)
        }
      }
      .width('100%').padding(12)
    }
    .width('100%').layoutWeight(1)
  }

  @Builder
  searchView(): void {
    Column() {
      Row() {
        TextInput({ placeholder: '关键词，如「明月」', text: this.keyword })
          .onChange((v: string) => { this.keyword = v; })
          .layoutWeight(1).height(42).fontSize(14)
          .onSubmit(() => { this.doSearch(); })
        Button('搜索').height(42).fontSize(13).margin({ left: 8 })
          .onClick(() => { this.doSearch(); })
      }
      .width('100%').padding({ left: 12, right: 12, top: 12 })

      if (this.loading) {
        Text('搜索中…').fontSize(13).fontColor('#999').padding(30)
      } else {
        List() {
          ForEach(this.results, (p: Poem) => {
            ListItem() { this.poemCard(p) }
          }, (p: Poem) => p.id)
        }
        .width('100%').layoutWeight(1).padding({ left: 12, right: 12, top: 8 })
      }
    }
    .width('100%').layoutWeight(1)
  }

  @Builder
  feihuaView(): void {
    Column() {
      Column() {
        Text('输入一个字，找出含这个字的诗句').fontSize(13).fontColor('#666')
        Row() {
          TextInput({ placeholder: '月', text: this.feiChar })
            .onChange((v: string) => { this.feiChar = v; })
            .width(80).height(44).fontSize(18).textAlign(TextAlign.Center)
            .onSubmit(() => { this.doFeihua(); })
          Button('开局').height(44).fontSize(13).margin({ left: 10 })
            .onClick(() => { this.doFeihua(); })
        }
        .margin({ top: 12 })
      }
      .width('100%').padding(16).backgroundColor('#fff').borderRadius(12)
      .alignItems(HorizontalAlign.Center)

      if (this.loading) {
        Text('查找中…').fontSize(13).fontColor('#999').padding(30)
      } else {
        List() {
          ForEach(this.feiResults, (item: FeihuaLine) => {
            ListItem() {
              Column() {
                Text(`${item.title} · ${item.author}`).fontSize(11).fontColor('#999')
                ForEach(item.lines, (line: string) => {
                  Text(line).fontSize(14).fontColor('#333').lineHeight(24).margin({ top: 6 })
                }, (line: string) => line)
              }
              .width('100%').padding(14).backgroundColor('#fff').borderRadius(12).margin({ bottom: 12 })
              .alignItems(HorizontalAlign.Start)
            }
          }, (item: FeihuaLine) => item.id)
        }
        .width('100%').layoutWeight(1).padding({ left: 12, right: 12, top: 12 })
      }
    }
    .width('100%').layoutWeight(1)
  }

  @Builder
  favoritesView(): void {
    Column() {
      if (this.loading) {
        Text('加载中…').fontSize(13).fontColor('#999').padding(30)
      } else {
        List() {
          ForEach(this.favorites, (p: Poem) => {
            ListItem() { this.poemCard(p) }
          }, (p: Poem) => p.id)
        }
        .width('100%').layoutWeight(1).padding({ left: 12, right: 12, top: 12 })
        if (this.favorites.length === 0) {
          Text('还没有收藏，遇到喜欢的点个星标吧').fontSize(13).fontColor('#999').padding(30)
        }
      }
    }
    .width('100%').layoutWeight(1)
  }
}
