"""Replace the two original demo events with the six profile honors."""
from django.db import migrations


AWARDS = (
    ("2026 机器人技能大赛", "一等奖 · 队长"),
    ("ROBOTAC", "全国二等奖"),
    ("睿抗机器人开发者大赛", "全国三等奖 · 队长"),
    ("蓝桥杯 C/C++ 程序设计大学 B 组", "全国三等奖"),
    ("深圳大学学习之星", "二等奖"),
    ("深圳大学双创之星", "三等奖"),
)


def import_awards(apps, schema_editor):
    events = apps.get_model("blogs", "Milestone").objects.using(schema_editor.connection.alias)
    # Only remove the exact enrollment entry installed by 0003.
    events.filter(year=2025, month=9, title="入读深圳大学",
                  description="进入人工智能学院，开始学习人工智能专业。").delete()
    previous = events.filter(year=2026, month=None, title="机器人技能大赛一等奖",
                             description="作为队长参加 2026 机器人技能大赛。")
    title, result = AWARDS[0]
    if events.filter(year=2026, title=title).exists():
        previous.delete()
    else:
        previous.update(title=title, description=result)
    for name, prize in AWARDS:
        if not events.filter(year=2026, title=name).exists():
            events.create(year=2026, title=name, description=prize)


class Migration(migrations.Migration):
    dependencies = [("blogs", "0003_gallery_milestones_and_interactions")]
    operations = [migrations.RunPython(import_awards, migrations.RunPython.noop)]
