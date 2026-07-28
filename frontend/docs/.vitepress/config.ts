import { defineConfig } from 'vitepress'

export default defineConfig({
  lang: 'zh-CN',
  title: 'DevOps Control Plane',
  description: 'DevOps Control Plane 产品文档',
  base: '/docs/',
  outDir: '../../app/documentation',
  cleanUrls: false,

  themeConfig: {
    nav: [
      { text: '文档首页', link: '/' },
      { text: '快速开始', link: '/guide/getting-started' },
    ],

    sidebar: [
      {
        text: '使用指南',
        items: [
          { text: '快速开始', link: '/guide/getting-started' },
        ],
      },
    ],

    outline: {
      level: [2, 3],
      label: '本页目录',
    },

    search: {
      provider: 'local',
      options: {
        translations: {
          button: {
            buttonText: '搜索文档',
            buttonAriaLabel: '搜索文档',
          },
          modal: {
            displayDetails: '显示详情',
            resetButtonTitle: '清除搜索',
            backButtonTitle: '关闭搜索',
            noResultsText: '没有找到相关结果',
            footer: {
              selectText: '选择',
              navigateText: '切换',
              closeText: '关闭',
            },
          },
        },
      },
    },

    docFooter: {
      prev: '上一篇',
      next: '下一篇',
    },

    darkModeSwitchLabel: '外观',
    lightModeSwitchTitle: '切换到浅色模式',
    darkModeSwitchTitle: '切换到深色模式',
    langMenuLabel: '切换语言',
    skipToContentLabel: '跳转到正文',
    returnToTopLabel: '返回顶部',
    sidebarMenuLabel: '菜单',
  },
})
