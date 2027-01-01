"""Two/three-character seals: geometry-driven width, stroke balance and ink-bbox spacing."""
import math
import random
import numpy as np
from PIL import Image, ImageChops, ImageFilter
import seal_typography as typography
import compare_new_seal_fonts_full_matrix as common
import compare_square_seal_organic_v4 as frame
import compare_gourd_oval_seal_shapes as texture

# Explicit single-stroke characters, never an aspect-ratio classification of all glyphs.
SINGLE_STROKES=frozenset('一丨丶丿乙亅')


def padded(mask,pad=8):
    result=Image.new('L',(mask.width+2*pad,mask.height+2*pad),0)
    result.paste(mask,(pad,pad));return result


def stroke(mask):
    return typography.measure_stroke_width(np.asarray(padded(mask)))


def render(text,path,color,seed,mode):
    if len(text) not in (2,3):raise ValueError('自适应竖章仅接受二字或三字')
    originals=[common.tight_glyph(c,path,680) for c in text]
    axial=[c in SINGLE_STROKES and max(g.size)/max(1,min(g.size))>=3 for c,g in zip(text,originals)]
    normals=[]
    for g,is_axial in zip(originals,axial):
        scale=min(220/g.width,220/g.height)
        normals.append(g.resize((max(1,round(g.width*scale)),max(1,round(g.height*scale))),Image.Resampling.LANCZOS))
    multi_widths=[g.width for g,a in zip(normals,axial) if not a]
    target=min(220,float(np.percentile(multi_widths,75))*1.10) if multi_widths else 180
    results=[]
    for index,(strength,label) in enumerate([(0.88,'稍收'),(1.0,'均衡'),(1.12,'稍放')]):
        masks=[];meta=[]
        for char,g,base,is_axial in zip(text,originals,normals,axial):
            factor=1 if char in SINGLE_STROKES else min(1.60,max(1,target/base.width))
            factor=min(1.60,1+(factor-1)*strength)
            masks.append(base.resize((max(1,round(base.width*factor)),base.height),Image.Resampling.LANCZOS))
            meta.append({'character':char,'source_size':list(g.size),'single_stroke_protected':char in SINGLE_STROKES,
                         'axial_single_stroke':is_axial,'optical_width_factor':round(factor,4)})
        weights=[stroke(g) for g,a in zip(masks,axial) if not a]
        target_weight=max(10,min(22,float(np.median(weights)))) if weights else 14.0
        regular_widths=[g.width for g,a in zip(masks,axial) if not a]
        single_length=min(180,float(np.median(regular_widths))*0.86) if regular_widths else 160
        balanced=[]
        for i,(g,original,is_axial) in enumerate(zip(masks,originals,axial)):
            if is_axial:
                # The long axis occupies a modest span; the short axis follows peer strokes.
                # Never inflate the short axis to the height/width of an ordinary character cell.
                horizontal=original.width>=original.height
                size=(round(single_length),round(target_weight)) if horizontal else (round(target_weight),200)
                fitted=original.resize(size,Image.Resampling.LANCZOS)
                reference=padded(fitted)
                report=typography.structure_preservation_report(reference,reference,actual_size=64)
                meta[i].update({'stroke_target':target_weight,'single_stroke_orientation':'horizontal' if horizontal else 'vertical',
                                'single_stroke_policy':'long_axis_limited_short_axis_matches_peer_strokes',
                                'balance_radius':0,'balance_fallback':False,'balance_structure_qa':report})
            else:
                reference=padded(g)
                before_weight=typography.measure_stroke_width(reference)
                adjusted,radius=typography.adjust_to_stroke_weight(np.asarray(reference),target_weight,current_weight=before_weight,max_radius=3)
                adjusted=Image.fromarray(adjusted)
                report=typography.structure_preservation_report(reference,adjusted,actual_size=64)
                fallback=not report['passed']
                fitted=reference if fallback else adjusted
                fitted=fitted.crop(fitted.getbbox())
                meta[i].update({'stroke_before_balance':before_weight,'stroke_target':target_weight,
                                'balance_radius':0 if fallback else radius,'balance_fallback':fallback,'balance_structure_qa':report})
            balanced.append(fitted)
            meta[i]['stroke_after_balance']=round(stroke(fitted),3)
        gap=max(14,round(target_weight*1.6))
        content_w=max(g.width for g in balanced)
        content_h=sum(g.height for g in balanced)+gap*(len(balanced)-1)
        border=max(8,min(18,round(target_weight*0.85)))
        size=(math.ceil((content_w+2*border)/0.78),math.ceil((content_h+2*border)/0.80))
        width,height=size
        fill=frame.square_fill_mask(size).copy()
        inner=frame.eroded_square_mask(border,size).copy()
        outline=ImageChops.subtract(fill,inner)
        safe=frame.eroded_square_mask(border+3,size).copy()
        placed=[];y=round((height-content_h)/2)
        for i,g in enumerate(balanced):
            mask=Image.new('L',size,0)
            mask.paste(g,(round((width-g.width)/2),y))
            if ImageChops.subtract(mask,safe).getbbox():raise ValueError('自适应排版超出安全框')
            meta[i]['bbox']=list(mask.getbbox());placed.append(mask);y+=g.height+gap
        glyphs=Image.new('L',size,0)
        for mask in placed:glyphs=ImageChops.lighter(glyphs,mask)
        alpha=ImageChops.lighter(outline,glyphs) if mode=='yang' else ImageChops.subtract(fill,glyphs)
        image=texture.apply_ink_texture(alpha,color,mode,random.Random(seed+index))
        texture_fallback=False
        for i,mask in enumerate(placed):
            # Check actual canvas scaling, not a separately enlarged glyph crop.
            if mode=='yang':
                support=mask.point(lambda x:255 if x else 0)
                after=ImageChops.multiply(image.getchannel('A'),support)
            else:
                after=mask  # Texture changes ink alpha, never the transparent cut-out geometry.
            report=typography.structure_preservation_report(mask,after,actual_size=64)
            meta[i]['final_structure_qa']=report
            if not report['passed']:texture_fallback=True
        if texture_fallback:
            # Prefer intact glyphs to decorative damage. Same color/opacity, no texture.
            image=Image.new('RGBA',size,(*color['rgb'],0))
            image.putalpha(alpha.point(lambda x:round(x*color['opacity'][mode]/255)))
            for i,mask in enumerate(placed):
                after=ImageChops.multiply(image.getchannel('A'),mask.point(lambda x:255 if x else 0)) if mode=='yang' else mask
                final_report=typography.structure_preservation_report(mask,after,actual_size=64)
                meta[i]['final_structure_qa_after_fallback']=final_report
                if not final_report['passed']:raise ValueError('实际尺寸结构检查未通过')
        results.append((image,{'label':label,'layout':'adaptive_vertical','glyphs':meta,'canvas_size':list(size),
                              'ink_bbox_gap_px':gap,'stroke_target':target_weight,'texture_fallback':texture_fallback,
                              'review_required':True,'seed':seed+index}))
    return results
