import re

class CleanerService:
    """文档清理服务：去页眉页脚、处理特殊符号、规范化空白等"""

    @staticmethod
    def clean_markdown(content: str) -> str:
        # 1. 统一换行符
        content = content.replace('\r\n', '\n').replace('\r', '\n')

        # 2. 去除常见页眉页脚模式（如重复出现的短行、页码、日期等）
        content = CleanerService._remove_headers_footers(content)

        # 3. 去除多余空白行（超过2个连续换行压缩为2个）
        content = re.sub(r'\n{3,}', '\n\n', content)

        # 4. 去除行尾多余空格
        content = '\n'.join(line.rstrip() for line in content.split('\n'))

        # 5. 处理特殊Unicode符号（全角空格、零宽字符等）
        content = CleanerService._normalize_special_chars(content)

        # 6. 去除孤立的无意义短行（可能是页眉页脚残留）
        content = CleanerService._remove_isolated_short_lines(content)

        # 7. 规范化Markdown标题（确保#后有空格）
        content = re.sub(r'^(#{1,6})([^#\s])', r'\1 \2', content, flags=re.MULTILINE)

        # 8. 去除图片和超链接（保留纯文本内容）
        content = CleanerService._remove_images_links(content)

        return content.strip()

    @staticmethod
    def _remove_headers_footers(content: str) -> str:
        lines = content.split('\n')
        cleaned = []
        for line in lines:
            stripped = line.strip()
            # 匹配页码：纯数字、"第X页"、"Page X of Y"
            if re.fullmatch(r'\d+', stripped):
                continue
            if re.search(r'^(第\s*\d+\s*[页页]|Page\s+\d+\s*(of\s+\d+)?)$', stripped, re.IGNORECASE):
                continue
            # 匹配常见页眉页脚分隔线
            if re.fullmatch(r'[-_=\*\s]{3,}', stripped):
                continue
            # 匹配重复出现的文档属性行（如文件名、作者、日期等短行）
            if len(stripped) < 30 and re.search(r'(版权所有|All Rights Reserved|Confidential|内部资料|严禁外传)', stripped, re.IGNORECASE):
                continue
            cleaned.append(line)
        return '\n'.join(cleaned)

    @staticmethod
    def _normalize_special_chars(content: str) -> str:
        # 全角空格 -> 普通空格
        content = content.replace('\u3000', ' ')
        # 零宽空格、零宽连接符等不可见字符
        content = re.sub(r'[\u200b\u200c\u200d\ufeff\u2060]', '', content)
        # 不间断空格 -> 普通空格
        content = content.replace('\u00a0', ' ')
        # 多个普通空格压缩为一个
        content = re.sub(r' {2,}', ' ', content)
        # 制表符 -> 4个空格
        content = content.replace('\t', '    ')
        return content

    @staticmethod
    def _remove_isolated_short_lines(content: str) -> str:
        lines = content.split('\n')
        cleaned = []
        for i, line in enumerate(lines):
            stripped = line.strip()
            # 如果一行非常短且前后都是空行，可能是页眉页脚残留
            if len(stripped) < 10 and stripped and not stripped.startswith('#'):
                prev_empty = i == 0 or lines[i - 1].strip() == ''
                next_empty = i == len(lines) - 1 or lines[i + 1].strip() == ''
                if prev_empty and next_empty:
                    # 进一步判断是否为无意义内容（纯符号、纯数字、单个词）
                    if re.fullmatch(r'[\W\d]+', stripped) or len(stripped.split()) <= 2:
                        continue
            cleaned.append(line)
        return '\n'.join(cleaned)

    @staticmethod
    def _remove_images_links(content: str) -> str:
        # 去除Markdown图片: ![alt](url)
        content = re.sub(r'!\[([^\]]*)\]\([^)]+\)', r'\1', content)
        # 去除Markdown链接，保留链接文本: [text](url) -> text
        content = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', content)
        # 去除裸URL
        content = re.sub(r'https?://\S+', '', content)
        return content
