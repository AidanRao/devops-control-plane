import { h } from 'vue'
import DefaultTheme from 'vitepress/theme'
import './custom.css'

const returnToConsole = () =>
  h(
    'a',
    {
      class: 'docs-console-link',
      href: '/',
      target: '_self',
    },
    '返回控制台',
  )

export default {
  extends: DefaultTheme,
  Layout: () =>
    h(DefaultTheme.Layout, null, {
      'nav-bar-content-after': returnToConsole,
      'nav-screen-content-after': returnToConsole,
    }),
}
