import boundaries from 'eslint-plugin-boundaries'
import tseslint from 'typescript-eslint'
import vueParser from 'vue-eslint-parser'

const layerRules = [
  { from: { type: 'app' }, allow: { to: { type: ['app', 'pages', 'widgets', 'features', 'entities', 'shared'] } } },
  { from: { type: 'pages' }, allow: { to: { type: ['pages', 'widgets', 'features', 'entities', 'shared'] } } },
  { from: { type: 'widgets' }, allow: { to: { type: ['widgets', 'features', 'entities', 'shared'] } } },
  { from: { type: 'features' }, allow: { to: { type: ['features', 'entities', 'shared'] } } },
  { from: { type: 'entities' }, allow: { to: { type: ['entities', 'shared'] } } },
  { from: { type: 'shared' }, allow: { to: { type: ['shared'] } } },
]

export default [
  {
    ignores: ['dist/**', '../app/static/**'],
  },
  {
    files: ['src/**/*.ts'],
    languageOptions: {
      parser: tseslint.parser,
      parserOptions: {
        sourceType: 'module',
      },
    },
  },
  {
    files: ['src/**/*.vue'],
    languageOptions: {
      parser: vueParser,
      parserOptions: {
        parser: tseslint.parser,
        extraFileExtensions: ['.vue'],
        sourceType: 'module',
      },
    },
  },
  {
    files: ['src/**/*.{ts,vue}'],
    plugins: {
      boundaries,
    },
    settings: {
      'boundaries/elements': [
        { type: 'app', pattern: 'src/app/**' },
        { type: 'pages', pattern: 'src/pages/**' },
        { type: 'widgets', pattern: 'src/widgets/**' },
        { type: 'features', pattern: 'src/features/**' },
        { type: 'entities', pattern: 'src/entities/**' },
        { type: 'shared', pattern: 'src/shared/**' },
      ],
    },
    rules: {
      'boundaries/dependencies': [
        'error',
        {
          default: 'disallow',
          rules: layerRules,
        },
      ],
    },
  },
  {
    files: ['src/{app,pages,widgets,features,entities}/**/*.{ts,vue}'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          paths: [
            {
              name: 'reka-ui',
              message: '业务代码必须通过 @/shared/ui 使用 Reka UI。',
            },
            {
              name: 'element-plus',
              importNames: ['ElDialog', 'ElMessage', 'ElMessageBox', 'ElNotification'],
              message: '请使用 @/shared/ui 和 @/shared/lib/uiFeedback 中的统一浮层与反馈 API。',
            },
          ],
        },
      ],
    },
  },
]
