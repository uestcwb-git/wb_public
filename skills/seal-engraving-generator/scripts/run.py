#!/usr/bin/env python3
"""Portable seal generation. Fonts and helpers resolve relative to this file."""
from __future__ import annotations
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import random
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / '.deps'), str(Path(__file__).resolve().parent)]
if sys.version_info < (3, 10):
    raise SystemExit('需要 Python 3.10 或更新版本。')
try:
    import numpy as np
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageFilter
    from fontTools.ttLib import TTFont
    from opencc import OpenCC
    import generate_seal_shortlist as dense
    import compare_square_seal_yuan_dense_v5 as v5
    import compare_square_seal_organic_v4 as frame
    import compare_new_seal_fonts_full_matrix as common
    import compare_gourd_oval_seal_shapes as texture
    import adaptive_vertical
except ModuleNotFoundError as exc:
    print(json.dumps({'status':'dependency_missing','module':exc.name,
        'next_step':'使用同一 Python 运行 scripts/setup.py，然后重试。'},ensure_ascii=False))
    raise SystemExit(3)

FONT_DIR = ROOT / 'assets'
FONTS = json.loads((FONT_DIR / 'fonts.json').read_text(encoding='utf-8'))
S2T, T2S = OpenCC('s2t'), OpenCC('t2s')
LABEL_PATH = FONT_DIR / 'SealPreviewUI.ttf'
from font_cache import ensure_font, FontUnavailable
FONT_PATHS = {}

def font_path(font):
    return FONT_PATHS.get(font['id'], FONT_DIR / font['file'])


def is_han(ch):
    cp = ord(ch)
    return (0x3400 <= cp <= 0x4DBF or 0x4E00 <= cp <= 0x9FFF
            or 0xF900 <= cp <= 0xFAFF or 0x20000 <= cp <= 0x323AF)


def coverage(text, font, keep_text=False):
    path = font_path(font)
    with TTFont(path, lazy=True) as face:
        cmap = face.getBestCmap() or {}
        supported = {c for c, name in cmap.items() if name != '.notdef'}
    variants = [text] if keep_text else list(dict.fromkeys([S2T.convert(text), text, T2S.convert(text)]))
    reports = [{'text':v,'missing':list(dict.fromkeys(c for c in v if ord(c) not in supported))} for v in variants]
    # Preserve phrase-aware conversion first. Only if all complete variants fail,
    # use a supported simplified/traditional form for each character, within one font.
    if not keep_text and all(r['missing'] for r in reports):
        alternatives = [[v[i] for v in variants if len(v) == len(text)] for i in range(len(text))]
        hybrid = ''.join(next((c for c in cs if ord(c) in supported), text[i]) for i,cs in enumerate(alternatives))
        if hybrid not in variants:
            reports.append({'text':hybrid,'missing':list(dict.fromkeys(c for c in hybrid if ord(c) not in supported))})
    valid = next((r for r in reports if not r['missing']), None)
    return {'font':font['id'],'label':font['label'],'rendered_text':valid['text'] if valid else None,
            'variants':reports,'supported':bool(valid)}


def dense_seals(text, font, color, seed, mode):
    path = font_path(font)
    layout_seed = frame.stable_layout_seed(text, path) ^ 0x5A17D3
    masks = v5.fit_dense_glyphs(text,path,font['glyph_bold'],frame.eroded_square_mask(10),layout_seed)
    fills = dense.width_fill_metrics(masks)
    target = dense.adaptive_target_fill(fills,0.97)
    factors = dense.candidate_factors(text,fills,target,1.0)
    factors, balance = dense.actual_size_balance_factors(text,masks,factors,0.90,64)
    result = []
    for i,(strength,label) in enumerate([(0.88,'稍收'),(1.0,'均衡'),(1.12,'稍放')]):
        f = dense.interpolate_factors(factors,strength)
        image,metrics = dense.render_candidate(text,masks,f,path,color,0.90,seed+i,64)
        failures = []
        if metrics['contact_metrics']['max_adjacent_overlap_ratio'] > 0.02: failures.append('字符重叠')
        if metrics['clipped_ratio_before_safe_mask'] > 0.005: failures.append('字形裁切')
        if not metrics['structure_preservation']['passed']: failures.append('结构检查未通过')
        if failures: continue
        if mode == 'yin':
            layout = dense.layout_candidate_masks(masks,f,0.90)
            placed,_ = dense.balance_stroke_weights(layout['placed'])
            glyphs = dense.combine_masks(placed,(layout['width'],layout['height']))
            alpha = ImageChops.subtract(layout['fill'],glyphs)
            image = texture.apply_ink_texture(alpha,color,'yin',random.Random(seed+i))
        result.append((image,{'label':label,'layout':'dense_four','metrics':metrics,
                      'optical_factors':f,'review_required':True,'seed':seed+i}))
    return result


def basic_seals(text,font,color,seed,mode):
    """Proportional layout for 1–6 characters and a conservative dense fallback."""
    count = len(text)
    if count == 1:
        size=(680,680);cells=[(0.16,0.16,0.84,0.84)]
    elif count in (2,3):
        size=(440,720) if count==2 else (380,840)
        step=0.76/count
        cells=[(0.16,0.12+i*step,0.84,0.12+(i+1)*step-0.025) for i in range(count)]
    elif count==4:
        size=(640,680);cells=[(0.52,0.13,0.87,0.48),(0.52,0.52,0.87,0.87),
                              (0.13,0.13,0.48,0.48),(0.13,0.52,0.48,0.87)]
    else:
        size=(840,680)
        if count==5:
            cells=[(0.65,0.13,0.88,0.48),(0.65,0.52,0.88,0.87),(0.385,0.325,0.615,0.675),
                   (0.12,0.13,0.35,0.48),(0.12,0.52,0.35,0.87)]
        else:
            cells=[(x,y,x+0.23,y+0.35) for x in (0.65,0.385,0.12) for y in (0.13,0.52)]
    path=font_path(font);result=[];w,h=size
    fill=frame.square_fill_mask(size).copy()
    inner=frame.eroded_square_mask(16,size).copy()
    outline=ImageChops.subtract(fill,inner)
    for index,(scale,label) in enumerate([(0.88,'疏朗'),(0.94,'均衡'),(0.99,'紧凑')]):
        masks=[];details=[]
        for char,cell in zip(text,cells):
            glyph=common.tight_glyph(char,path,680)
            if font['glyph_bold'] >= 3: glyph=glyph.filter(ImageFilter.MaxFilter(font['glyph_bold']))
            x0,y0,x1,y1=cell;cw,ch=(x1-x0)*w,(y1-y0)*h
            factor=min(cw*scale/glyph.width,ch*scale/glyph.height)
            fitted=glyph.resize((max(1,round(glyph.width*factor)),max(1,round(glyph.height*factor))),Image.Resampling.LANCZOS)
            mask=Image.new('L',size,0)
            mask.paste(fitted,(round(x0*w+(cw-fitted.width)/2),round(y0*h+(ch-fitted.height)/2)))
            if ImageChops.subtract(mask,inner).getbbox(): raise ValueError('基础排版超出内框')
            masks.append(mask);details.append({'character':char,'bbox':mask.getbbox()})
        glyphs=dense.combine_masks(masks,size)
        alpha=ImageChops.lighter(outline,glyphs) if mode=='yang' else ImageChops.subtract(fill,glyphs)
        image=texture.apply_ink_texture(alpha,color,mode,random.Random(seed+index))
        result.append((image,{'label':label,'layout':'proportional_basic','glyphs':details,
                             'review_required':True,'seed':seed+index}))
    return result


def label_font(size):
    return ImageFont.truetype(str(LABEL_PATH),size)


def preview(records,destination,text,font_label,mode):
    cell_w=360;header=112;cell_h=452
    canvas=Image.new('RGB',(cell_w*len(records),header+cell_h),(247,243,233))
    draw=ImageDraw.Draw(canvas)
    draw.text((26,20),'篆刻印章 · '+('朱文' if mode=='yang' else '白文'),font=label_font(30),fill=(51,48,42))
    draw.text((26,68),S2T.convert('中山王篆' if font_label=='敬峰中山王篆' else font_label)+'  |  從右向左、每列從上到下',font=label_font(18),fill=(114,104,89))
    for i,r in enumerate(records):
        image=Image.open(r['asset']).convert('RGBA');image.thumbnail((290,300),Image.Resampling.LANCZOS)
        x=i*cell_w+(cell_w-image.width)//2;y=header+22+(300-image.height)//2
        canvas.paste(image,(x,y),image)
        draw.text((i*cell_w+28,header+335),r['id']+' · '+S2T.convert(r['label']),font=label_font(24),fill=(70,61,51))
        small=Image.open(r['actual_size']).convert('RGBA')
        canvas.paste(small,(i*cell_w+28,header+377),small)
        draw.text((i*cell_w+108,header+398),'小尺寸預覽',font=label_font(16),fill=(114,104,89))
    canvas.save(destination,quality=93)


def execute(args):
    if args.list_fonts:
        return {'status':'ok','fonts':FONTS}
    text=''.join((args.text or '').split())
    if not 1<=len(text)<=6 or not all(is_han(c) for c in text):
        return {'status':'unsupported_input','message':'当前版本支持 1～6 个汉字，请提供准确印文；不会自行增删文字。','original_text':text}
    if args.font!='auto' and args.font not in [f['id'] for f in FONTS]:
        return {'status':'unsupported_font','message':'可选字体：auto、chongxi、shuowen、jingfeng。'}
    fonts=[f for f in FONTS if args.font in ('auto',f['id'])]
    checks=[];unavailable=[];candidates=[];selected=None;attempts=[]
    color=next(c for c in common.COLORS if c['slug']==args.color)
    for font in fonts:
        try:
            FONT_PATHS[font['id']]=ensure_font(font,offline=args.offline)
        except (FontUnavailable,OSError) as exc:
            unavailable.append({'font':font['id'],'reason':str(exc)})
            continue
        check=coverage(text,font,args.keep_text);checks.append(check)
        if args.check or not check['supported']:continue
        rendered=check['rendered_text']
        try:
            if len(rendered)==4:
                try:candidates=dense_seals(rendered,font,color,args.seed,args.mode)
                except (ValueError,RuntimeError) as exc: attempts.append({'font':font['id'],'dense_error':str(exc)})
            if not candidates and len(rendered) in (2,3):
                candidates=adaptive_vertical.render(rendered,font_path(font),color,args.seed,args.mode)
            if not candidates:candidates=basic_seals(rendered,font,color,args.seed,args.mode)
            selected=(font,rendered);break
        except (ValueError,RuntimeError,OSError) as exc:
            attempts.append({'font':font['id'],'error':str(exc)});candidates=[]
    if args.check:
        status='ok' if any(c['supported'] for c in checks) else 'font_unavailable' if unavailable else 'missing_glyphs'
        return {'status':status,'original_text':text,'coverage':checks,'unavailable_fonts':unavailable}
    if not selected:
        status='font_unavailable' if unavailable else 'render_failed' if any(c['supported'] for c in checks) else 'missing_glyphs'
        message=('部分字体未能下载或不可用，不能据此断言缺字。可联网重试或使用已缓存的字体。' if unavailable else
                 '已尝试本包字体及繁简对应形式，仍不能可靠生成这段印文。请查看逐字体缺字信息。')
        return {'status':status,'message':message,'original_text':text,'coverage':checks,
                'attempts':attempts,'unavailable_fonts':unavailable}
    font,rendered=selected
    output=Path(args.output_root).expanduser().resolve()/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8])
    output.mkdir(parents=True,exist_ok=False);records=[]
    for i,(image,recipe) in enumerate(candidates):
        key=chr(65+i);asset=output/('candidate-'+key+'.png');image.save(asset)
        small=image.copy();small.thumbnail((64,64),Image.Resampling.LANCZOS)
        actual=output/('candidate-'+key+'-64px.png');small.save(actual)
        alpha=np.asarray(image.getchannel('A'))
        if not np.any(alpha) or not np.any(alpha==0): raise ValueError('输出必须含非空印迹和透明背景')
        record=dict(id=key,label=recipe['label'],asset=str(asset),actual_size=str(actual),recipe=recipe)
        records.append(record)
    notice='\n'.join((ROOT/'references'/f).read_text(encoding='utf-8') for f in (
        ['chongxi-NOTICE.txt'] if font['id']=='chongxi' else ['shuowen-NOTICE.txt'] if font['id']=='shuowen' else ['jingfeng-OFL.txt']))
    (output/'字体来源.txt').write_text(notice,encoding='utf-8')
    contact=output/'preview.jpg';preview(records,contact,rendered,font['label'],args.mode)
    manifest={'status':'candidates_ready','original_text':text,'rendered_text':rendered,
        'text_form_changed':text!=rendered,'font':font,'mode':args.mode,'color':args.color,
        'preview':str(contact),'output_dir':str(output),'candidates':records,'coverage':checks,
        'attempts':attempts,'unavailable_fonts':unavailable,'selection':'pending_user_choice',
        'note':'候选已生成；自动检查不等于篆法及审美鉴定，请查看实际字形。'}
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    return manifest


def main():
    parser=argparse.ArgumentParser(description='篆刻印章生成器')
    parser.add_argument('--text')
    parser.add_argument('--font',default='auto')
    parser.add_argument('--mode',choices=['yang','yin'],default='yang',help='朱文 / 白文')
    parser.add_argument('--color',choices=['cinnabar','deep','aged'],default='cinnabar')
    parser.add_argument('--seed',type=int,default=20261024)
    parser.add_argument('--output-root',default='seal-output')
    parser.add_argument('--keep-text',action='store_true',help='保留输入字形，不尝试繁简转换')
    parser.add_argument('--offline',action='store_true',help='仅使用内置或缓存字体，不下载')
    parser.add_argument('--check',action='store_true',help='仅检查覆盖，不生成图像')
    parser.add_argument('--list-fonts',action='store_true')
    result=execute(parser.parse_args())
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['status'] in ('ok','candidates_ready') else 2

if __name__=='__main__':
    raise SystemExit(main())
