"""仅供发行测试在隔离样本同步版本展示。"""


def set_entry_version(root, old, new):
    paths = [root / 'SKILL.md'] if (root / 'SKILL.md').exists() else [
        root / 'agent-workflow/SKILL.md', root / 'experiments/frontier/skill/SKILL.md']
    for path in paths:
        text = path.read_text(encoding='utf-8')
        text = text.replace(f'  version: "{old}"', f'  version: "{new}"', 1)
        text = text.replace(f'本版是 `agent-workflow` `{old}`', f'本版是 `agent-workflow` `{new}`', 1)
        path.write_text(text, encoding='utf-8')
