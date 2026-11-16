"""2026 GZU suggestions; records also accept actual historical/custom programme names."""
from flask import abort

CS='计算机科学与技术学院'
DATA='大数据与信息工程学院'
COLLEGES=[CS,DATA]
ALIASES={'计算机学院':CS,'大数据学院':DATA}
TYPE_ALIASES={'学硕':'academic','学博':'academic','学术型':'academic','学术学位':'academic',
              '专硕':'professional','专博':'professional','专业型':'professional','专业学位':'professional'}
CATALOG={
    CS:{
        '本科生':{'':['计算机科学与技术','信息安全','人工智能','软件工程','保密技术','网络工程','数字媒体技术','空间信息与数字技术']},
        '硕士':{'academic':['计算机科学与技术','软件工程'],'professional':['计算机技术','人工智能','网络与信息安全']},
        '博士':{'academic':['软件工程'],'professional':['电子信息']},
    },
    DATA:{
        '本科生':{'':['电子科学与技术','电子信息科学与技术','通信工程','物联网工程','数据科学与大数据技术','信息管理与信息系统']},
        '硕士':{'academic':['电子科学与技术','信息与通信工程'],'professional':['电子信息']},
        '博士':{'academic':['电子科学与技术'],'professional':[]},
    },
}
FIELDS={
    CS:{'博士':{'电子信息':['大数据技术与工程','人工智能','新一代电子信息技术（含量子技术等）','控制工程']}},
    DATA:{'硕士':{'电子信息':['新一代电子信息技术（含量子技术等）','通信工程（含宽带网络、移动通信等）','集成电路工程','大数据技术与工程']}},
}


def catalog():
    return dict(colleges=COLLEGES,majors=CATALOG,fields=FIELDS)


def validate(level,college='',degree_type='',major='',major_field=''):
    values=[(v or '').strip() for v in [college,degree_type,major,major_field]]
    college,degree_type,major,major_field=values
    college=ALIASES.get(college,college);degree_type=TYPE_ALIASES.get(degree_type,degree_type)
    if any(len(v)>120 or (v and not v.isprintable()) for v in values):abort(400,'学院、专业和专业领域最多120字，不能含控制字符。')
    if degree_type not in {'','academic','professional'}:abort(400,'学位类型须为学术学位或专业学位。')
    if level=='本科生' and degree_type:abort(400,'本科生不设置学硕／专硕等研究生学位类型。')
    if level in {'硕士','博士'} and major and not degree_type:abort(400,'填写研究生专业时，请同时选择学位类型。')
    return dict(college=college or None,degree_type=degree_type or None,major=major,major_field=major_field)


def type_label(level,kind):
    return ('学硕' if kind=='academic' else '专硕') if level=='硕士' and kind else ('学博' if kind=='academic' else '专博') if level=='博士' and kind else ''


def sample(level,index):
    if level=='本科生':
        college=COLLEGES[index%2];options=CATALOG[college][level][''][:5] if college==CS else CATALOG[college][level]['']
        return validate(level,college,'',options[(index//2)%len(options)])
    if level=='博士':
        if index%3==0:return validate(level,CS,'academic','软件工程')
        if index%3==1:return validate(level,CS,'professional','电子信息',['大数据技术与工程','人工智能'][index%2])
        return validate(level,DATA,'academic','电子科学与技术')
    if index%3==0:return validate(level,CS,'academic',['计算机科学与技术','软件工程'][(index//3)%2])
    if index%3==1:return validate(level,CS,'professional',['计算机技术','人工智能','网络与信息安全'][(index//3)%3])
    return validate(level,DATA,'professional','电子信息','大数据技术与工程')
