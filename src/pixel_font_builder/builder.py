from __future__ import annotations

from collections import UserList
from collections.abc import Mapping
from copy import copy, deepcopy
from os import PathLike
from typing import Any

import fontTools.fontBuilder
import fontTools.ttLib
from bdffont import BdfFont
from dfont import DFont
from pcffont import PcfFontBuilder

from pixel_font_builder import opentype, dfont, bdf, pcf
from pixel_font_builder.glyph import Glyph
from pixel_font_builder.meta import MetaInfo
from pixel_font_builder.metric import FontMetric


class FontBuilder:
    font_metric: FontMetric
    meta_info: MetaInfo
    glyphs: list[Glyph]
    character_mapping: dict[int, str]
    kerning_values: dict[tuple[str, str], int]
    opentype_config: opentype.Config
    dfont_config: dfont.Config
    bdf_config: bdf.Config
    pcf_config: pcf.Config

    def __init__(self) -> None:
        self.font_metric = FontMetric()
        self.meta_info = MetaInfo()
        self.glyphs = []
        self.character_mapping = {}
        self.kerning_values = {}
        self.opentype_config = opentype.Config()
        self.dfont_config = dfont.Config()
        self.bdf_config = bdf.Config()
        self.pcf_config = pcf.Config()

    def __copy__(self) -> FontBuilder:
        builder = FontBuilder()
        builder.font_metric = self.font_metric
        builder.meta_info = self.meta_info
        builder.glyphs = self.glyphs
        builder.character_mapping = self.character_mapping
        builder.kerning_values = self.kerning_values
        builder.opentype_config = self.opentype_config
        builder.dfont_config = self.dfont_config
        builder.bdf_config = self.bdf_config
        builder.pcf_config = self.pcf_config
        return builder

    def __deepcopy__(self, memo: dict[int, Any]) -> FontBuilder:
        builder = FontBuilder()
        builder.font_metric = self.font_metric.deepcopy()
        builder.meta_info = self.meta_info.deepcopy()
        builder.glyphs = [glyph.deepcopy() for glyph in self.glyphs]
        builder.character_mapping = self.character_mapping.copy()
        builder.kerning_values = self.kerning_values.copy()
        builder.opentype_config = self.opentype_config.deepcopy()
        builder.dfont_config = self.dfont_config.deepcopy()
        builder.bdf_config = self.bdf_config.deepcopy()
        builder.pcf_config = self.pcf_config.deepcopy()
        return builder

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, FontBuilder):
            return NotImplemented
        return (self.font_metric == other.font_metric and
                self.meta_info == other.meta_info and
                self.glyphs == other.glyphs and
                self.character_mapping == other.character_mapping and
                self.kerning_values == other.kerning_values and
                self.opentype_config == other.opentype_config and
                self.dfont_config == other.dfont_config and
                self.bdf_config == other.bdf_config and
                self.pcf_config == other.pcf_config)

    def prepare_glyphs(
            self,
            no_color_mode: bool = False,
    ) -> tuple[list[str], dict[str, Glyph]]:
        glyph_order = ['.notdef']
        name_to_glyph = {}
        color_only_glyphs = set()

        for glyph in self.glyphs:
            if glyph.name in name_to_glyph:
                raise RuntimeError(f'duplicate glyph name: {glyph.name!r}')

            if glyph.name != '.notdef':
                glyph_order.append(glyph.name)
                if glyph.is_color_raster_only:
                    color_only_glyphs.add(glyph.name)

            name_to_glyph[glyph.name] = glyph

        if '.notdef' not in name_to_glyph:
            raise RuntimeError("missing glyph: '.notdef'")

        for code_point, glyph_name in self.character_mapping.items():
            if code_point < 0:
                raise RuntimeError(f'code point must be greater than or equal to 0, got {code_point!r}')

            if glyph_name not in name_to_glyph:
                raise RuntimeError(f'missing glyph in character mapping for code point {code_point!r}: {glyph_name!r}')

        for (left_glyph_name, right_glyph_name), _ in self.kerning_values.items():
            if left_glyph_name not in name_to_glyph:
                raise RuntimeError(f'missing left glyph in kerning pair {(left_glyph_name, right_glyph_name)!r}: {left_glyph_name!r}')

            if right_glyph_name not in name_to_glyph:
                raise RuntimeError(f'missing right glyph in kerning pair {(left_glyph_name, right_glyph_name)!r}: {right_glyph_name!r}')

        if no_color_mode:
            glyph_order = [
                glyph_name
                for glyph_name in glyph_order
                if glyph_name not in color_only_glyphs
            ]
            name_to_glyph = {
                glyph_name: glyph
                for glyph_name, glyph in name_to_glyph.items()
                if glyph_name not in color_only_glyphs
            }

        return glyph_order, name_to_glyph

    def prepare_character_mapping(
            self,
            name_to_glyph: Mapping[str, Glyph],
    ) -> dict[int, str]:
        return {
            code_point: glyph_name
            for code_point, glyph_name in self.character_mapping.items()
            if glyph_name in name_to_glyph
        }

    def prepare_kerning_values(
            self,
            name_to_glyph: Mapping[str, Glyph],
    ) -> dict[tuple[str, str], int]:
        return {
            (left_glyph_name, right_glyph_name): offset
            for (left_glyph_name, right_glyph_name), offset in self.kerning_values.items()
            if left_glyph_name in name_to_glyph and right_glyph_name in name_to_glyph
        }

    def to_otf_builder(
            self,
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
            flavor: opentype.Flavor | None = None,
    ) -> fontTools.fontBuilder.FontBuilder:
        return opentype.create_font_builder(self, False, outline_table_mode, bitmap_table_mode, flavor)

    def save_otf(
            self,
            file_path: str | PathLike[str],
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
            flavor: opentype.Flavor | None = None,
    ) -> None:
        self.to_otf_builder(outline_table_mode, bitmap_table_mode, flavor).save(file_path)

    def to_otf_woff_builder(
            self,
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> fontTools.fontBuilder.FontBuilder:
        return self.to_otf_builder(outline_table_mode, bitmap_table_mode, opentype.Flavor.WOFF)

    def save_otf_woff(
            self,
            file_path: str | PathLike[str],
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> None:
        self.to_otf_woff_builder(outline_table_mode, bitmap_table_mode).save(file_path)

    def to_otf_woff2_builder(
            self,
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> fontTools.fontBuilder.FontBuilder:
        return self.to_otf_builder(outline_table_mode, bitmap_table_mode, opentype.Flavor.WOFF2)

    def save_otf_woff2(
            self,
            file_path: str | PathLike[str],
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> None:
        self.to_otf_woff2_builder(outline_table_mode, bitmap_table_mode).save(file_path)

    def to_ttf_builder(
            self,
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
            flavor: opentype.Flavor | None = None,
    ) -> fontTools.fontBuilder.FontBuilder:
        return opentype.create_font_builder(self, True, outline_table_mode, bitmap_table_mode, flavor)

    def save_ttf(
            self,
            file_path: str | PathLike[str],
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
            flavor: opentype.Flavor | None = None,
    ) -> None:
        self.to_ttf_builder(outline_table_mode, bitmap_table_mode, flavor).save(file_path)

    def to_ttf_woff_builder(
            self,
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> fontTools.fontBuilder.FontBuilder:
        return self.to_ttf_builder(outline_table_mode, bitmap_table_mode, opentype.Flavor.WOFF)

    def save_ttf_woff(
            self,
            file_path: str | PathLike[str],
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> None:
        self.to_ttf_woff_builder(outline_table_mode, bitmap_table_mode).save(file_path)

    def to_ttf_woff2_builder(
            self,
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> fontTools.fontBuilder.FontBuilder:
        return self.to_ttf_builder(outline_table_mode, bitmap_table_mode, opentype.Flavor.WOFF2)

    def save_ttf_woff2(
            self,
            file_path: str | PathLike[str],
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> None:
        self.to_ttf_woff2_builder(outline_table_mode, bitmap_table_mode).save(file_path)

    def to_ms_bitmap_ttf_builder(self) -> fontTools.fontBuilder.FontBuilder:
        return self.to_ttf_builder(opentype.OutlineTableMode.BLANK_GLYPHS, opentype.BitmapTableMode.STANDARD)

    def save_ms_bitmap_ttf(self, file_path: str | PathLike[str]) -> None:
        self.to_ms_bitmap_ttf_builder().save(file_path)

    def to_otb_builder(self) -> fontTools.fontBuilder.FontBuilder:
        return self.to_ttf_builder(opentype.OutlineTableMode.ZERO_LENGTH, opentype.BitmapTableMode.STANDARD)

    def save_otb(self, file_path: str | PathLike[str]) -> None:
        self.to_otb_builder().save(file_path)

    def to_dfont_builder(self) -> DFont:
        return dfont.create_font_builder(self)

    def save_dfont(self, file_path: str | PathLike[str]) -> None:
        self.to_dfont_builder().save(file_path)

    def to_bdf_builder(self) -> BdfFont:
        return bdf.create_font_builder(self)

    def save_bdf(self, file_path: str | PathLike[str]) -> None:
        self.to_bdf_builder().save(file_path)

    def to_pcf_builder(self) -> PcfFontBuilder:
        return pcf.create_font_builder(self)

    def save_pcf(self, file_path: str | PathLike[str]) -> None:
        self.to_pcf_builder().save(file_path)

    def copy(self) -> FontBuilder:
        return copy(self)

    def deepcopy(self) -> FontBuilder:
        return deepcopy(self)


class FontCollectionBuilder(UserList[FontBuilder]):
    def __copy__(self) -> FontCollectionBuilder:
        return FontCollectionBuilder(self)

    def __deepcopy__(self, memo: dict[int, Any]) -> FontCollectionBuilder:
        return FontCollectionBuilder((builder.deepcopy() for builder in self))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, FontCollectionBuilder):
            return NotImplemented
        return super().__eq__(other)

    def to_otc_builder(
            self,
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> fontTools.ttLib.TTCollection:
        return opentype.create_font_collection_builder(self, False, outline_table_mode, bitmap_table_mode)

    def save_otc(
            self,
            file_path: str | PathLike[str],
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
            share_tables: bool = True,
    ) -> None:
        self.to_otc_builder(outline_table_mode, bitmap_table_mode).save(file_path, share_tables)

    def to_ttc_builder(
            self,
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
    ) -> fontTools.ttLib.TTCollection:
        return opentype.create_font_collection_builder(self, True, outline_table_mode, bitmap_table_mode)

    def save_ttc(
            self,
            file_path: str | PathLike[str],
            outline_table_mode: opentype.OutlineTableMode = opentype.OutlineTableMode.NORMAL,
            bitmap_table_mode: opentype.BitmapTableMode = opentype.BitmapTableMode.NONE,
            share_tables: bool = True,
    ) -> None:
        self.to_ttc_builder(outline_table_mode, bitmap_table_mode).save(file_path, share_tables)

    def copy(self) -> FontCollectionBuilder:
        return copy(self)

    def deepcopy(self) -> FontCollectionBuilder:
        return deepcopy(self)
