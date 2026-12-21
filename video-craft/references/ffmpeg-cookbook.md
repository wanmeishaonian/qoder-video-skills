# FFmpeg 命令速查

> 以下均为 Windows PowerShell 可直接粘的写法。`in.mp4`/`out.mp4` 换成实际路径。

## 1. 信息探测

```powershell
# 全量元数据
ffprobe -v error -show_format -show_streams -of json in.mp4

# 只要时长/体积/码率
ffprobe -v error -show_entries format=duration,size,bit_rate -of json in.mp4

# 分辨率/帧率/编码
ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate,codec_name -of json in.mp4

# 帧数（慢，要解全片）
ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 in.mp4

# 关键帧时间戳
ffprobe -v error -select_streams v:0 -show_entries frame=pts_time,pict_type -of csv in.mp4 | Select-String "^I,"
```

## 2. 裁剪 / 拆分

```powershell
ffmpeg -ss 00:00:10 -i in.mp4 -t 30 -c copy out.mp4          # 快，吸附关键帧
ffmpeg -i in.mp4 -ss 10.500 -to 22.800 -c:v libx264 -c:a aac out.mp4  # 精确
ffmpeg -i in.mp4 -ss 83.456 -t 71.333 -c copy out.mp4        # 秒数写法
```

## 3. 合并

```powershell
@'
file 'D:\a\p1.mp4'
file 'D:\a\p2.mp4'
'@ | Set-Content list.txt -Encoding utf8
ffmpeg -f concat -safe 0 -i list.txt -c copy merged.mp4
```

## 4. 尺寸与画幅

```powershell
# 等比缩放到 1080p 并补边（不变形）
ffmpeg -i in.mp4 -vf "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2" out.mp4

# 竖屏 1080x1920（抖音/小红书）
ffmpeg -i in.mp4 -vf "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2" out.mp4

# 改帧率
ffmpeg -i in.mp4 -r 30 out.mp4
```

## 5. 转码 / 压缩

```powershell
ffmpeg -i in.mp4 -c:v libx264 -crf 23 -preset medium out.mp4        # 通用
ffmpeg -i in.mp4 -c:v libx264 -crf 18 -preset slow out.mp4          # 高质量
ffmpeg -i in.mp4 -c:v libx265 -crf 28 out.mp4                       # 更小体积（兼容性差）
ffmpeg -i in.mp4 -c:v libvpx-vp9 -crf 30 -b:v 0 out.webm            # WebM
ffmpeg -i in.mp4 -b:v 2M -maxrate 2.5M -bufsize 5M out.mp4          # 定码率
```

CRF 参考：18≈肉眼无损 / 23≈默认好 / 28≈明显压缩 / 32+ 糊。

## 6. 音频

```powershell
ffmpeg -i in.mp4 -vn -acodec libmp3lame -q:a 2 out.mp3      # 抽音频
ffmpeg -i in.mp4 -i bgm.mp3 -map 0:v -map 1:a -c:v copy -shortest out.mp4  # 换音轨
ffmpeg -i in.mp4 -af "volume=1.5" out.mp4                    # 音量
ffmpeg -i in.mp4 -af "loudnorm=I=-16:TP=-1.5:LRA=11" out.mp4 # 平台响度标准化
```

## 7. 字幕

```powershell
ffmpeg -i in.mp4 -vf "subtitles=subs.srt:force_style='FontName=Microsoft YaHei,FontSize=22,PrimaryColour=&HFFFFFF&,OutlineColour=&H000000&,Outline=1'" -c:a copy out.mp4
ffmpeg -i in.mp4 -vf "ass=subs.ass" out.mp4
ffmpeg -i in.mp4 -map 0:s:0 out.srt
```

## 8. 关键帧 / 缩略图

```powershell
ffmpeg -i in.mp4 -vf "fps=1" frames\f_%04d.png                     # 每秒
ffmpeg -i in.mp4 -vf "fps=1/5,scale=640:-1" frames\f_%04d.png      # 每5秒
ffmpeg -i in.mp4 -vf "select='gt(scene,0.3)',scale=640:360" -vsync vfr frames\k_%04d.png  # 场景
ffmpeg -i in.mp4 -vf "select='eq(pict_type,I)'" -vsync vfr frames\i_%04d.png               # I帧
ffmpeg -i in.mp4 -vf "select='not(mod(n,900))',scale=320:180,tile=3x3" -frames:v 1 grid.jpg # 3x3 墙
ffmpeg -ss 3 -i in.mp4 -frames:v 1 -q:v 2 cover.jpg                                        # 抽封面
ffmpeg -i in.mp4 -vf "select='gt(scene,0.3)',showinfo" -f null - 2>&1 | Select-String pts_time  # 切点时间
```

## 9. 画面处理

```powershell
ffmpeg -i in.mp4 -vf "fade=t=in:st=0:d=1,fade=t=out:st=4:d=1" -af "afade=t=in:st=0:d=1,afade=t=out:st=4:d=1" out.mp4
ffmpeg -i in.mp4 -filter:v "setpts=0.5*PTS" -filter:a "atempo=2.0" out.mp4   # 2倍速
ffmpeg -i in.mp4 -vf "eq=brightness=0.06:contrast=1.2:saturation=1.3" out.mp4 # 调色
ffmpeg -i in.mp4 -vf "drawtext=text='@账号':fontsize=28:fontcolor=white@0.6:x=w-tw-24:y=h-th-24" out.mp4
ffmpeg -i in.mp4 -vf "crop=1080:1080:420:0" out.mp4                            # 中间裁方图
```

## 10. 批量（PowerShell 原生）

```powershell
Get-ChildItem *.mp4 | ForEach-Object {
  ffmpeg -y -i $_.FullName -c:v libx264 -crf 23 -preset fast ("out\" + $_.Name)
}
```

或 `python scripts/batch_process.py input\ output\ "-c:v libx264 -crf 23" -w 8`。

## 11. 常见报错

| 报错 | 原因 | 解法 |
|---|---|---|
| `moov atom not found` | 下载不完整 | 重新下载/校验体积 |
| `Invalid data found` | 文件损坏/非视频 | `ffprobe` 确认 |
| `fontselect: failed to find any fallback` | 字体名错 | `FontName=Microsoft YaHei` |
| `Conversion failed!` | 滤镜链语法错 | 逐个滤镜单独试 |
| 合并后只有第一段有声 | 编码不一致 | 去掉 `-c copy` 重编码 |
| 中文路径报错 | 编码问题 | 先 `cd` 到目录用文件名，别用全路径 |
