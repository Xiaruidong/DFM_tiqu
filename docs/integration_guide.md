# 系统集成与部署指南

## 完整项目结构

```
DFM_TiQu/
├── backend/                    # 后端服务
│   ├── main.py                # FastAPI服务入口
│   ├── services/
│   │   ├── llm_client.py      # DeepSeek API客户端
│   │   └── extraction.py      # 提取服务（待创建）
│   ├── schemas/
│   │   └── extraction_schema.py  # 数据模型（待创建）
│   ├── requirements.txt        # Python依赖
│   └── uploads/                # 临时文件目录
├── frontend/                   # 前端应用
│   ├── src/
│   │   ├── api/
│   │   │   └── extraction.ts   # API接口
│   │   ├── components/
│   │   │   └── PageContent.vue # 页面组件
│   │   ├── router/
│   │   │   └── index.ts        # 路由配置
│   │   ├── types/
│   │   │   └── extraction.ts   # TypeScript类型
│   │   ├── views/
│   │   │   ├── ExtractionPage.vue # 主页面
│   │   │   └── NotFound.vue      # 404页面
│   │   ├── App.vue            # 根组件
│   │   └── main.ts            # 应用入口
│   ├── package.json           # 前端依赖
│   └── vite.config.ts         # Vite配置
├── docs/                      # 文档
│   ├── image_extraction_schema.json  # 数据结构定义
│   ├── extraction_program_design.md   # 系统设计
│   ├── pdf_support.md         # PDF功能说明
│   ├── setup_guide.md         # 安装指南
│   ├── integration_guide.md   # 集成指南（本文件）
│   └── extraction_prompt.txt  # AI提示词模板
├── start.bat                  # Windows启动脚本
└── start.sh                   # Linux/Mac启动脚本
```

## 一键启动

### Windows
```bash
# 双击运行或命令行执行
start.bat
```

### Linux/Mac
```bash
# 添加执行权限
chmod +x start.sh

# 运行
./start.sh
```

## 手动启动

### 1. 后端服务

```bash
# 进入后端目录
cd backend

# 创建虚拟环境（首次）
python -m venv venv

# 激活虚拟环境
# Windows: venv\Scripts\activate
# Linux/Mac: source venv/bin/activate

# 安装依赖（首次）
pip install -r requirements.txt

# 设置API密钥
set DEEPSEEK_API_KEY=your-key  # Windows
export DEEPSEEK_API_KEY=your-key  # Linux/Mac

# 启动服务
python main.py
```

### 2. 前端应用

```bash
# 进入前端目录
cd frontend

# 安装依赖（首次）
npm install

# 启动开发服务器
npm run dev

# 访问 http://localhost:3001
```

## 环境要求

### 后端
- Python 3.9+
- poppler（PDF处理）
- DeepSeek API密钥

### 前端
- Node.js 16+
- npm 或 yarn

## 配置说明

### 后端配置

**环境变量：**
- `DEEPSEEK_API_KEY`: DeepSeek API密钥（必需）
- `UPLOAD_DIR`: 上传文件临时目录（默认：uploads）
- `MAX_FILE_SIZE`: 最大文件大小（默认：50MB）

### 前端配置

**开发环境 (.env.development)：**
- `VITE_API_BASE_URL`: 后端API地址
- `VITE_APP_TITLE`: 应用标题

**生产环境 (.env.production)：**
- `VITE_API_BASE_URL`: 生产环境API地址

## 功能特性

### ✅ 已实现
- 图片上传识别（PNG、JPG）
- PDF文件处理（单页/多页）
- 结构化数据提取
- 实时结果展示
- JSON数据导出
- 响应式设计

### 🚧 待完善
- 用户认证和权限
- 数据历史记录
- 批量处理
- 进度条显示
- 错误日志记录
- 性能监控

## API接口

### 提取信息
```
POST /api/extract
Content-Type: multipart/form-data

参数：
- file: 文件（图片或PDF）

响应：
{
  "extracted_data": {
    "metadata": {...},
    "dimensions": {...},
    "material_coating": {...},
    "technical_requirements": [...]
  }
}
```

### 健康检查
```
GET /api/health

响应：
{
  "status": "healthy",
  "service": "extraction-api"
}
```

## 部署建议

### 开发环境
- 前端：`npm run dev`（端口3001）
- 后端：`python main.py`（端口8000）

### 生产环境

#### Docker部署
```bash
# 构建镜像
docker build -t extraction-system .

# 运行容器
docker run -p 8000:8000 -p 3000:3000 extraction-system
```

#### 传统部署
1. 前端构建：`npm run build`
2. Nginx配置静态文件服务
3. 后端使用进程管理器（PM2、supervisor）

## 故障排除

### 常见问题

**1. PDF转换失败**
```bash
# 检查poppler安装
pdftoppm -v

# 重新安装
# Windows: 下载安装包
# Linux: sudo apt-get install poppler-utils
# Mac: brew install poppler
```

**2. API连接失败**
- 检查后端服务是否启动
- 验证端口配置
- 查看防火墙设置

**3. 前端构建失败**
```bash
# 清除缓存
rm -rf node_modules dist
npm install
npm run build
```

## 安全建议

1. **API密钥管理**
   - 使用环境变量存储
   - 定期轮换密钥
   - 不要提交到版本控制

2. **文件上传验证**
   - 限制文件类型
   - 检查文件大小
   - 扫描恶意文件

3. **HTTPS部署**
   - 使用SSL证书
   - 强制HTTPS访问
   - 配置安全头

4. **访问控制**
   - 实现用户认证
   - 设置访问权限
   - 限流保护

## 性能优化

### 后端优化
- 异步处理大文件
- 缓存转换结果
- 并行API调用
- 负载均衡

### 前端优化
- 代码分割
- 图片懒加载
- CDN加速
- 浏览器缓存

## 监控和日志

### 后端日志
- 访问日志
- 错误日志
- 性能指标

### 前端监控
- 错误追踪
- 用户行为分析
- 性能指标

## 扩展功能

### 可能的扩展
- 支持更多文件格式（DWG、DXF）
- OCR识别增强
- 多语言支持
- 移动端应用
- 数据分析和统计
- 与企业系统集成

## 维护和支持

### 版本更新
- 检查依赖更新
- 测试兼容性
- 备份数据

### 技术支持
- 查看文档
- 检查日志
- 联系开发团队

## 许可证

MIT License - 详见 LICENSE 文件
