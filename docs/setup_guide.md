# 完整安装指南

## 1. 系统依赖

### Windows
```bash
# 安装Python 3.9+
# 下载安装包：https://www.python.org/downloads/

# 安装poppler（PDF处理必需）
# 下载：http://blog.alivate.com.au/poppler-windows/
# 解压到 C:\Program Files\poppler
# 添加到系统PATH：C:\Program Files\poppler\Library\bin

# 验证安装
python --version
pdftoppm -h
```

### Linux
```bash
# 安装系统依赖
sudo apt-get update
sudo apt-get install -y python3.9 python3-pip poppler-utils

# 验证安装
python3 --version
pdftoppm -h
```

### macOS
```bash
# 安装Homebrew（如果未安装）
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 安装依赖
brew install python@3.9 poppler

# 验证安装
python3 --version
pdftoppm -h
```

## 2. Python依赖安装

```bash
# 进入后端目录
cd d:\vue_project\DFM_TiQu\backend

# 创建虚拟环境（推荐）
python -m venv venv

# 激活虚拟环境
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

## 3. API密钥配置

```bash
# 获取DeepSeek API密钥
# 访问：https://platform.deepseek.com/

# 设置环境变量
# Windows:
setx DEEPSEEK_API_KEY "your-api-key-here"

# Linux/macOS:
export DEEPSEEK_API_KEY="your-api-key-here"

# 或创建 .env 文件
echo "DEEPSEEK_API_KEY=your-api-key-here" > .env
```

## 4. 启动服务

```bash
# 启动后端服务
python main.py

# 服务地址：http://localhost:8000
# API文档：http://localhost:8000/docs
```

## 5. 前端集成

```bash
# 在前端目录安装依赖
cd d:\vue_project\DFM_TiQu
npm install element-plus axios

# 复制组件到项目
cp frontend/src/components/ImageUploader.vue src/components/

# 在页面中使用
```

## 6. 测试

### 使用curl测试
```bash
# 测试图片上传
curl -X POST http://localhost:8000/api/extract \
  -F "file=@test.jpg"

# 测试PDF上传
curl -X POST http://localhost:8000/api/extract \
  -F "file=@drawing.pdf"

# 健康检查
curl http://localhost:8000/api/health
```

### 使用Swagger UI测试
访问 http://localhost:8000/docs，使用交互式API文档测试

## 7. 常见问题

### PDF转换失败
```
错误：需要安装 poppler
解决：按照步骤1安装poppler并添加到PATH
```

### API调用超时
```
错误：大PDF文件处理超时
解决：
- 增加timeout参数
- 降低DPI设置
- 使用分页处理
```

### 内存不足
```
错误：处理大文件时内存溢出
解决：
- 增加系统内存
- 降低PDF转换DPI
- 使用异步处理队列
```

## 8. 生产部署

### 使用Docker
```bash
# 构建镜像
docker build -t extraction-api .

# 运行容器
docker run -p 8000:8000 \
  -e DEEPSEEK_API_KEY=your-key \
  -v ./uploads:/app/uploads \
  extraction-api
```

### 使用Nginx反向代理
```nginx
server {
    listen 80;
    server_name your-domain.com;

    location /api/ {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        client_max_body_size 50M;
    }
}
```

## 9. 监控和日志

```bash
# 查看服务日志
tail -f logs/extraction.log

# 监控API调用
# 访问 /metrics 端点（需要集成prometheus）
```

## 10. 安全建议

- 使用HTTPS（生产环境）
- 限制API调用频率
- 验证上传文件大小和类型
- 定期更新依赖包
- 使用环境变量存储敏感信息
