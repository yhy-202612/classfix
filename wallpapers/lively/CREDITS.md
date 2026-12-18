# Lively 壁纸目录

本目录保存用于识别作品的缩略图。对应作品及图片的权利归原作者所有。

- [Lively Wallpaper 官网目录](https://livelywallpaper.net/wallpapers/) 提供作品名称及封面。[官方署名页](https://livelywallpaper.net/attribution/)。
- `catalog.json` 的每项对应官网 CDN 文件名，封面地址为 `https://cdn.livelywallpaper.net/thumbs/<文件名>.jpg`。移除文件名中点号及其后版本号即可得到 `https://livelywallpaper.net/wallpapers/<作品名>/` 的路径段。
- [Rain](https://github.com/rocksdanister/rain/tree/threejs) 由 rocksdanister 发布，采用 [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/)。
- [Fluids](https://github.com/rocksdanister/WebGL-Fluid-Simulation/tree/lively) 基于 PavelDoGreat 的 WebGL Fluid Simulation，见[上游 MIT 许可](https://github.com/PavelDoGreat/WebGL-Fluid-Simulation/blob/master/LICENSE)。

封面经过缩小和 JPEG 重编码。完整项目和动图由用户在客户端选择后从来源网站获取。维护时从仓库根目录执行 `python client/tools/refresh_lively_covers.py`，使用单独的 `EVETECH_DATA_DIR` 避免复用旧缓存。提交前核对新增和移除的条目。
