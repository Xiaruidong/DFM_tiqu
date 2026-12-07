# 工程图纸信息提取系统 - 前端

基于 Vue 3 + TypeScript + Element Plus 的现代化前端应用。

## 功能特性

- ✅ 支持图片（PNG、JPG）上传和识别
- ✅ 支持 PDF 文件上传（单页/多页）
- ✅ 智能信息提取和结构化展示
- ✅ 实时结果预览和 JSON 导出
- ✅ 响应式设计，支持移动端
- ✅ 美观的 UI 和流畅的交互体验

## 技术栈

- **框架**: Vue 3 + Composition API
- **语言**: TypeScript
- **UI库**: Element Plus
- **构建工具**: Vite
- **HTTP客户端**: Axios
- **路由**: Vue Router 4

## 快速开始

### 安装依赖

```bash
# 进入前端目录
cd frontend

# 安装依赖
npm install
```

### 开发模式

```bash
# 启动开发服务器
npm run dev

# 访问 http://localhost:3000
```

### 生产构建

```bash
# 构建生产版本
npm run build

# 预览构建结果
npm run preview
```

## 项目结构

```
frontend/
├── src/
│   ├── api/                 # API 接口层
│   │   └── extraction.ts    # 提取服务接口
│   ├── assets/              # 静态资源
│   ├── components/          # 公共组件
│   │   └── PageContent.vue  # 页面内容展示组件
│   ├── router/              # 路由配置
│   │   └── index.ts
│   ├── types/               # TypeScript 类型定义
│   │   └── extraction.ts    # 提取数据类型
│   ├── views/               # 页面组件
│   │   ├── ExtractionPage.vue  # 主页面
│   │   └── NotFound.vue        # 404页面
│   ├── App.vue              # 根组件
│   └── main.ts              # 应用入口
├── public/                  # 公共资源
├── index.html               # HTML 模板
├── vite.config.ts           # Vite 配置
├── tsconfig.json            # TypeScript 配置
└── package.json             # 项目配置

## 环境配置

### 开发环境 (.env.development)
```
VITE_API_BASE_URL=http://localhost:8000
VITE_APP_TITLE=工程图纸信息提取系统
```

### 生产环境 (.env.production)
```
VITE_API_BASE_URL=https://your-production-api.com
VITE_APP_TITLE=工程图纸信息提取系统
```

## 主要功能

### 1. 文件上传
- 拖拽上传
- 点击选择
- 文件类型验证
- 文件大小限制

### 2. 信息提取
- 实时处理状态
- 进度提示
- 错误处理
- 超时控制

### 3. 结果展示
- 尺寸信息表格
- 材料镀层信息
- 技术要求列表
- 多页PDF标签页

### 4. 数据导出
- JSON 格式导出
- 文件命名规则
- 导出状态提示

## 组件说明

### ExtractionPage.vue
主页面组件，包含文件上传、选项配置、结果展示等功能。

### PageContent.vue
页面内容展示组件，负责展示提取的结构化数据。

## API 集成

前端通过 `/api/extract` 接口与后端通信：

```typescript
// 提取信息
extractionApi.extractInfo(file, options)

// 健康检查
extractionApi.healthCheck()

// 系统配置
extractionApi.getSystemConfig()
```

## 样式定制

项目使用 Element Plus 主题，可在 `main.ts` 中配置：

```typescript
app.use(ElementPlus, {
  // 主题配置
})
```

## 浏览器兼容性

- Chrome >= 87
- Firefox >= 78
- Safari >= 14
- Edge >= 88

## 性能优化

- 代码分割
- 组件懒加载
- 图片压缩
- 缓存策略

## 开发建议

1. 使用 TypeScript 类型检查
2. 遵循 Vue 3 最佳实践
3. 组件化和模块化开发
4. 代码风格统一

## 故障排除

### API 连接失败
检查后端服务是否启动，端口是否正确。

### 文件上传失败
检查文件大小限制和文件类型。

### 构建错误
清除 `node_modules` 重新安装依赖。

## License

MIT
