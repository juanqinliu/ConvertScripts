import pandas as pd
import json
import os


def find_column_by_keywords(columns, keywords):
    """根据关键词查找列索引，支持模糊匹配"""
    for i, col in enumerate(columns):
        col_str = str(col).lower().strip()
        for keyword in (keywords if isinstance(keywords, list) else [keywords]):
            if keyword.lower() in col_str:
                return i
    return None

def find_header_row(df):
    """自动查找表头行，通过寻找包含*题目的行"""
    for i, row in df.iterrows():
        row_str = str(row[0]).lower() if not pd.isna(row[0]) else ""
        if "*题目" in row_str or "题目" in row_str or "*题目标题" in row_str or "题目标题" in row_str:
            return i
    return 0


def get_column_name(header_row, col_idx):
    """获取列标题名称"""
    if hasattr(header_row, 'iloc'):
        val = header_row.iloc[col_idx]
    else:
        val = header_row[col_idx]
        
    if not pd.isna(val):
        return str(val).lower().strip()
    return ""


def convert_excel_to_txt(excel_file, output_txt=None):
    """
    将Excel转换为TXT格式，适应多种模板
    :param excel_file: Excel文件路径
    :param output_txt: 输出TXT文件路径 (可选)
    :return: 转换后的字符串 (如果output_txt为None)
    """
    xls = pd.ExcelFile(excel_file)
    all_sheets = xls.sheet_names
    result = []
    
    # 统计信息
    stats = {
        "单项选择题": 0,
        "多项选择题": 0,
        "判断题": 0,
        "填空题": 0,
        "其他": 0
    }

    print(f"开始处理文件: {excel_file}")
    print(f"包含工作表: {all_sheets}")

    for sheet in all_sheets:
        # 跳过说明页
        if "说明" in sheet or sheet == "Sheet1":
            continue
            
        # 移除对"四季度"的强制过滤，以适应更多文件
        # if "四季度" not in sheet:
        #     continue

        try:
            df = pd.read_excel(xls, sheet_name=sheet)
        except Exception as e:
            print(f"读取工作表 {sheet} 失败: {e}")
            continue
        
        # 跳过空的工作表
        if df.empty or len(df) == 0:
            print(f"跳过空工作表: {sheet}")
            continue
        
    # 优先检查df.columns是否包含表头信息
        # 只有当能区分出题目列和答案列（或者只找到题目列且内容不长）时，才认为df.columns是表头
        header_in_columns = False
        
        # 定位题目和答案列
        col_q_idx = find_column_by_keywords(df.columns, ["*题目", "题目", "题干", "*题目标题", "题目标题"])
        col_a_idx = find_column_by_keywords(df.columns, ["*参考答案", "参考答案", "*答案", "答案"])
        
        # 判定逻辑：
        # 1. 如果同时找到了题目和答案列，且它们不是同一列 -> 是表头
        # 2. 如果只找到了题目列，且该列内容长度小于50（避免匹配到长段说明文字） -> 是表头
        if col_q_idx is not None and col_a_idx is not None:
            if col_q_idx != col_a_idx:
                header_in_columns = True
        elif col_q_idx is not None:
            # 检查列名长度，避免匹配到说明文档
            if len(str(df.columns[col_q_idx])) < 50:
                header_in_columns = True
        
        if header_in_columns:
            header_row = df.columns
            start_row = 0
        else:
            # 查找表头行
            header_row_idx = find_header_row(df)
            
            # 确保表头行索引在有效范围内
            if header_row_idx >= len(df):
                print(f"跳过工作表 {sheet}: 表头行索引超出范围")
                continue
                
            header_row = df.iloc[header_row_idx]
            start_row = header_row_idx + 1

        # 自动识别列索引
        question_col = find_column_by_keywords(header_row, ["*题目", "题目", "题干", "*题目标题", "题目标题"])
        answer_col = find_column_by_keywords(header_row, ["*参考答案", "参考答案", "*答案", "答案"])
        
        # 对于填空题，需要找填空类型列
        fill_type_col = None
        if "填空" in sheet:
            fill_type_col = find_column_by_keywords(header_row, ["填空类型", "*填空类型"])
        
        # 识别选项列
        option_col_indices = []
        for col in range(len(header_row)):
            col_name = get_column_name(header_row, col)
            if "选项" in col_name:
                option_col_indices.append(col)

        # 如果找不到列，尝试使用默认索引
        if question_col is None:
            question_col = 0
        if answer_col is None:
            answer_col = 1

        print(f"处理工作表: {sheet}")
        print(f"  题目列索引: {question_col}, 答案列索引: {answer_col}")
        if fill_type_col is not None:
            print(f"  填空类型列索引: {fill_type_col}")
        if option_col_indices:
            print(f"  选项列索引: {option_col_indices}")

        # 处理有效数据行
        sheet_count = 0
        for i in range(start_row, len(df)):
            row = df.iloc[i]
            
            # 检查题目列是否为空
            if pd.isna(row[question_col]):
                continue

            question = str(row[question_col]).strip()
            
            # 获取答案
            answer = ""
            if "填空" in sheet and fill_type_col is not None:
                # 填空题：填空类型列的下一列是实际答案
                target_col = fill_type_col + 1
                if target_col < len(row) and not pd.isna(row[target_col]):
                    answer = str(row[target_col]).strip()
            else:
                # 选择题和判断题：答案列
                if answer_col is not None and answer_col < len(row) and not pd.isna(row[answer_col]):
                    answer = str(row[answer_col]).strip()
                
                # 映射答案
                if answer == "对":
                    answer = "正确"
                elif answer == "错":
                    answer = "错误"

            # 处理选项
            options = []
            for col in option_col_indices:
                opt = str(row[col]).strip() if col < len(row) and not pd.isna(row[col]) else ""
                if opt:
                    options.append(opt)

            # 特殊处理：如果是填空题且没有找到选项列，但有答案，
            # 则将答案作为唯一的选项，并将ans设置为"A"，以匹配output.txt的格式
            if "填空" in sheet and not options and answer:
                options = [answer]
                answer = "A"

            # 构建JSON对象
            # 将选项用###连接，并作为列表的唯一元素
            joined_options = "###".join(options)
            item = {
                "q": question,
                "a": [joined_options] if options else [],
                "ans": answer
            }
            result.append(item)
            sheet_count += 1
            
            # 统计题目类型
            if "单项" in sheet or "单选" in sheet:
                stats["单项选择题"] += 1
            elif "多项" in sheet or "多选" in sheet:
                stats["多项选择题"] += 1
            elif "判断" in sheet:
                stats["判断题"] += 1
            elif "填空" in sheet:
                stats["填空题"] += 1
            else:
                stats["其他"] += 1
        
        print(f"  已提取 {sheet_count} 道题目")

    # 输出统计信息
    print(f"\n📊 转换统计:")
    total = sum(stats.values())
    for question_type, count in stats.items():
        if count > 0:
            print(f"  {question_type}: {count} 道")
    print(f"  总计: {total} 道题目")

    # 生成结果字符串
    output_lines = []
    for item in result:
        output_lines.append(json.dumps(item, ensure_ascii=False, sort_keys=True))
    
    output_content = "\n".join(output_lines) + "\n"

    # 如果指定了输出文件，则写入
    if output_txt:
        with open(output_txt, "w", encoding="utf-8") as f:
            f.write(output_content)
        return None
    else:
        return output_content


if __name__ == "__main__":
    # 默认处理 副本铁路货运员题库75道.xlsx
    excel_file = "/home/ljq/Desktop/MYX/铁路货运员题库【四季度抽考题库】.xlsx"
    
    # 也可以支持命令行参数
    import sys
    if len(sys.argv) > 1:
        excel_file = sys.argv[1]

    filename = os.path.basename(excel_file).split(".")[0]
    output_file = os.path.join(os.path.dirname(excel_file), filename + ".txt")

    if os.path.exists(excel_file):
        convert_excel_to_txt(excel_file, output_file)
        print(f"\n✅ 转换完成，结果已保存至 {output_file}")
    else:
        print(f"❌ 未找到文件：{excel_file}")
