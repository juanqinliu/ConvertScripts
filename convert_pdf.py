# -*- coding: utf-8 -*-
import pdfplumber
import json
import re
import os


def standardize_options(text):
    """
    标准化选项格式，将所有选项统一为 A. B. C. D. 格式
    支持多种格式：
    - A. B. C. D.    (标准格式)
    - A 内容 B 内容  (空格分隔)
    - A、内容 B、内容 (中文顿号)
    - A .内容        (点号前有空格)
    """
    lines = text.split('\n')
    result_lines = []
    
    for line in lines:
        # 统计这行有多少个可能的选项标识
        # 匹配: A. A、 A．A B. B、B．B 等（支持全角和半角点号）
        option_indicators = len(re.findall(r'\b[A-F][\s\.\、．]', line))
        
        # 检查是否是单独一行的选项（以选项标识开头）
        is_single_option_line = re.match(r'^\s*[A-F][\s\.\、．]', line)
        
        # 如果有2个或以上选项标识，或者是单独一行的选项，认为是选项行
        if option_indicators >= 2 or is_single_option_line:
            # 步骤1: 将中文顿号替换为点号 "A、" -> "A."
            standardized_line = re.sub(r'\b([A-F])、', r'\1.', line)
            
            # 步骤2: 将全角点号替换为半角点号 "A．" -> "A."
            standardized_line = re.sub(r'\b([A-F])．', r'\1.', standardized_line)
            
            # 步骤3: 将 "A 内容" 替换为 "A.内容" (只处理字母后直接跟空格的情况)
            # 但要排除已经是 "A." 的情况
            standardized_line = re.sub(r'\b([A-F])\s+(?![\.])', r'\1.', standardized_line)
            
            # 步骤4: 清理 "A ." -> "A."
            standardized_line = re.sub(r'\b([A-F])\s+\.', r'\1.', standardized_line)
            
            result_lines.append(standardized_line)
        else:
            # 不像选项行，保持原样
            result_lines.append(line)
    
    return '\n'.join(result_lines)


def parse_pdf_to_txt(pdf_path, output_txt):
    """
    将PDF格式的考试题目转换为JSON格式的TXT文件
    """
    result = []
    
    with pdfplumber.open(pdf_path) as pdf:
        full_text = ""
        # 提取所有页面的文本
        for page in pdf.pages:
            full_text += page.extract_text() + "\n"
    
    # 按题目分割 - 匹配题号（数字+点）
    # 使用正则表达式匹配题目，支持多行
    lines = full_text.split('\n')
    
    # 初始化变量
    question_type = ""  # 单项选择、多项选择、判断题
    
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        
        # 跳过空行
        if not line:
            i += 1
            continue
        
        # 识别题型标题
        if "一、单项选择" in line or "单项选择题" in line:
            question_type = "单项选择"
            i += 1
            continue
        elif "二、多项选择" in line or "多项选择题" in line:
            question_type = "多项选择"
            i += 1
            continue
        elif "三、判断题" in line or "判断题" in line:
            question_type = "判断题"
            i += 1
            continue
        
        # 匹配题号开头（数字. 或 数字、），题号后面可以为空
        question_match = re.match(r'^(\d+)[\.\．、]\s*(.*)', line)
        
        if question_match:
            # 开始新题
            question_num = question_match.group(1)
            question_text = question_match.group(2)
            
            # 保存当前题型（避免在收集过程中被修改）
            current_question_type = question_type
            
            # 特殊处理：如果题号后面没有内容或内容很少（比如只有题号），
            # 向前查找，看前一行是否有题目文本
            if not question_text.strip() or len(question_text.strip()) < 3:
                # 题号单独成行，检查前一行
                if i > 0:
                    prev_line = lines[i-1].strip()
                    # 如果前一行不是空行、不是题号、不是题型标题，就把它加入
                    if prev_line and not re.match(r'^\d+[\.\．、]\s*', prev_line) and \
                       "选择" not in prev_line and "判断题" not in prev_line:
                        question_text = prev_line + "\n" + question_text
            
            # 收集这道题的所有文本（从题号到下一题或题型标题）
            full_question_text = question_text + "\n"
            i += 1
            
            while i < len(lines):
                line = lines[i].strip()
                
                # 检查是否遇到新的题型标题或下一题
                if "一、单项选择" in line or "单项选择题" in line:
                    question_type = "单项选择"
                    i += 1
                    break
                elif "二、多项选择" in line or "多项选择题" in line:
                    question_type = "多项选择"
                    i += 1
                    break
                elif "三、判断题" in line or "判断题" in line:
                    question_type = "判断题"
                    i += 1
                    break
                elif re.match(r'^\d+[\.\．、]\s*', line):
                    # 下一题开始
                    break
                
                # 跳过空行和纯数字行（页码）
                if line and not re.match(r'^\d+$', line):
                    full_question_text += line + "\n"
                
                i += 1
            
            # 现在处理收集到的完整题目文本
            # 1. 标准化选项格式
            standardized_text = standardize_options(full_question_text)
            
            # 2. 判断题处理
            if current_question_type == "判断题":
                # 提取判断题答案
                current_answer = ""
                current_question = standardized_text
                current_options = []
                
                # 匹配括号中的答案：（√）或（×）
                answer_match = re.search(r'[（(]\s*([√×✓✗])\s*[）)]', standardized_text)
                if answer_match:
                    ans = answer_match.group(1)
                    current_answer = "正确" if ans in ['√', '✓'] else "错误"
                    # 移除答案符号
                    current_question = standardized_text[:answer_match.start()] + standardized_text[answer_match.end():]
                else:
                    # 尝试匹配其他格式的答案
                    answer_match = re.search(r'[。\s]([√×✓✗对错正确错误])$', standardized_text)
                    if answer_match:
                        ans = answer_match.group(1)
                        current_answer = "正确" if ans in ['√', '✓', '对', '正确'] else "错误"
                        current_question = standardized_text[:answer_match.start()]
                
                current_question = current_question.strip()
            
            # 3. 选择题处理
            else:
                # 查找第一个"A."的位置
                a_option_match = re.search(r'\bA\.', standardized_text)
                
                if a_option_match:
                    # "A."之前是题目和答案
                    before_options = standardized_text[:a_option_match.start()]
                    options_text = standardized_text[a_option_match.start():]
                    
                    # 从"A."之前的文本中提取答案
                    current_answer = ""
                    current_question = ""
                    
                    # 优先尝试：引号或括号后直接跟答案的情况
                    # 匹配: "ABC 或 "C 或 ）。ABCD 或 ）ABCD 等格式（支持中英文引号）
                    # 答案后可能有换行符，所以不用$而是匹配到最后的答案字母
                    # U+201C=", U+201D=", U+0022=", U+FF09=）, U+0029=)
                    special_ans_match = re.search(r'[\u201c\u201d\u0022\uff09\u0029]\s*\.?\s*([A-F]{1,6})[\s\n]*$', before_options)
                    if special_ans_match:
                        current_answer = special_ans_match.group(1)
                        # 从题目中移除答案部分（包括标点）
                        current_question = before_options[:special_ans_match.start(1)].strip()
                    else:
                        # 常规方法：答案是最后一个由A-F组成的独立字母序列
                        # 支持多种分隔符：空格、句号、括号、引号等
                        tokens = re.split(r'[\s。）)""\(\（，、]+', before_options)
                        
                        for token in reversed(tokens):
                            token = token.strip()
                            if token and 1 <= len(token) <= 6 and re.match(r'^[A-F]+$', token):
                                current_answer = token
                                # 从题目中移除答案
                                ans_pos = before_options.rfind(token)
                                current_question = before_options[:ans_pos].strip()
                                break
                        
                        # 如果还是没找到答案，整个before_options都是题目
                        if not current_answer:
                            current_question = before_options.strip()
                    
                    # 提取选项（现在都是标准化的"A."格式）
                    current_options = []
                    option_matches = re.findall(r'([A-Z])\.([^A-Z\.]+?)(?=\s*[A-Z]\.|$)', options_text, re.DOTALL)
                    
                    for opt_letter, opt_text in option_matches:
                        opt_text = opt_text.strip()
                        if opt_text:
                            current_options.append(opt_text)
                else:
                    # 没有找到选项，可能是格式异常的题目
                    current_question = standardized_text.strip()
                    current_answer = ""
                    current_options = []
            
            # 保存这道题
            item = {
                "q": current_question.strip(),
                "a": ["###".join(current_options)] if current_options else [],
                "ans": current_answer.strip()
            }
            result.append(item)
        else:
            i += 1
    
    # 写入TXT文件
    with open(output_txt, "w", encoding="utf-8") as f:
        for item in result:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    
    return len(result)


if __name__ == "__main__":
    pdf_file = "/home/ljq/Desktop/MYX/3.pdf"
    filename = pdf_file.split("/")[-1].split(".")[0]
    output_file = filename + ".txt"
    
    if os.path.exists(pdf_file):
        try:
            count = parse_pdf_to_txt(pdf_file, output_file)
            print(f"转换完成，共处理 {count} 道题目")
            print(f"结果已保存至 {output_file}")
        except Exception as e:
            print(f"转换失败：{str(e)}")
            import traceback
            traceback.print_exc()
    else:
        print(f"未找到文件：{pdf_file}")

