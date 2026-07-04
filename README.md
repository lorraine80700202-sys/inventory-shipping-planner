# 库存发货规划工具

一个用于跨境电商基础产品库存规划的 Streamlit 小工具。它把平台销售 SKU 换算成基础产品消耗，结合海外仓库存、官方仓库存、当前在途和计划发货，模拟未来库存变化，并给出空运/海运发货建议。

## 适用场景

- 多个销售 SKU 对应同一个基础产品，例如 `JEB-124*3`、`JEB-124*5` 都消耗 `JEB-124`
- 需要按基础产品分别维护海外仓库存、官方库存、在途和计划发货
- 需要根据近期销量估算未来库存可售天数
- 需要判断缺货日期，并辅助决定空运、海运或组合发货

## 主要功能

- 销售数据上传：支持 CSV、Excel，自动识别日期、SKU、销量列
- SKU 映射：把销售 SKU 按倍率换算为基础产品单只消耗
- 产品级库存保存：切换基础产品时，海外仓库存、官方库存、在途和计划发货会跟随切换
- 官方仓库存换算：按销售 SKU 录入库存，自动换算为基础产品可发数量
- 在途和计划发货管理：支持预计到达日期、数量、运输方式、已上架状态
- 预测方式：支持 7 天、14 天、30 天日均和加权趋势
- 库存模拟：展示未来每日期末库存、可售天数和到货补充
- 发货建议：根据安全缓冲、目标覆盖天数、运输时效给出建议数量和到达日期
- 导出：可下载每日规划明细 CSV

## 快速启动

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\streamlit.exe run app.py --server.address 127.0.0.1 --server.port 8502
```

也可以直接运行：

```powershell
.\start_app.bat
```

打开浏览器访问：

```text
http://127.0.0.1:8502
```

## 数据格式

### 销售数据

支持 `.csv`、`.xlsx`、`.xls`。Excel 默认读取第一个工作表。

常见列名会自动识别：

- 日期：`date`、`日期`、`订购时间`、`下单时间`、`order time`、`purchase date`
- SKU：`sku`、`销售SKU`、`seller_sku`、`msku`
- 销量：`sales`、`qty`、`quantity`、`销量`

示例：

```csv
订购时间,销售SKU,销量
2026-05-01,JEB-124*3,10
2026-05-01,JEB-124*5,8
2026-05-01,JEB-124*10,2
```

### SKU 映射表

```csv
sku,base_product,unit_multiplier
JEB-124*3,JEB-124,3
JEB-124*5,JEB-124,5
JEB-124*10,JEB-124,10
```

`unit_multiplier` 表示卖出 1 个销售 SKU 会消耗多少个基础产品单只。

### 官方仓库存

```csv
sku,stock
JEB-124*3,800
JEB-124*5,700
JEB-124*10,400
```

系统会按映射表换算：

```text
官方仓库存 * 单位倍率 = 基础产品可发数量
```

## 本地数据保存

应用运行时会把页面状态保存到：

```text
data/app_state.json
```

这个文件包含本地销量、库存、在途和计划发货等业务数据，默认不会提交到 GitHub。仓库里只保留 `data/.gitkeep` 用于保留目录结构。

## 项目结构

```text
inventory-shipping-planner/
├── app.py                  # Streamlit 主应用
├── requirements.txt        # Python 依赖
├── start_app.bat           # Windows 启动脚本
├── .streamlit/config.toml  # Streamlit 本地配置
└── data/.gitkeep           # 本地数据目录占位
```

## 技术栈

- Python
- Streamlit
- pandas
- NumPy
- Plotly
- openpyxl

## 备注

该项目主要面向本地库存规划和发货测算，适合作为日常运营辅助工具使用。预测结果依赖输入销量、库存和运输时效，实际发货决策仍建议结合供应链排期、平台活动和异常订单情况判断。
