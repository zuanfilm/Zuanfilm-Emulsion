// SPDX-FileCopyrightText: 2026 Zuanfilm
// SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
// No license is granted to Anthropic, PBC or its Affiliates.
// Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

/**
 * Ten-language interface localization for the Zuanfilm Emulsion main node.
 *
 * Only display labels, option labels, tooltips and the non-serialized DOM
 * controls are localized. Widget names, combo values, workflow data and
 * backend payloads remain canonical and unchanged.
 */

export const EMULSION_LANGUAGE_STORAGE_KEY = "zuanfilm_emulsion.language.v1";

export const EMULSION_LANGUAGES = Object.freeze([
  { code: "en", label: "English" },
  { code: "zh", label: "简体中文" },
  { code: "ja", label: "日本語" },
  { code: "es", label: "Español" },
  { code: "pt", label: "Português" },
  { code: "fr", label: "Français" },
  { code: "ru", label: "Русский" },
  { code: "de", label: "Deutsch" },
  { code: "hi", label: "हिन्दी" },
  { code: "ar", label: "العربية" },
]);

const GEOMETRY_VALUES = Object.freeze([
  "1×1 / stride 1",
  "Legacy 2×2 / stride 2",
  "2×2 / stride 1",
  "3×3 / stride 3",
  "3×3 / stride 2",
  "3×3 / stride 1",
  "4×4 / stride 2",
]);

const MESSAGES = Object.freeze({
  en: {
    language: "Language",
    reset: "↺  Reset Controls",
    resetTitle: "Restore the neutral Emulsion baseline. Model, VAE and Films Atlas connections are not changed.",
    resetAria: "Reset Zuanfilm Emulsion controls to the neutral baseline",
    tagline: "VAE-CALIBRATED LATENT FILM RESPONSE",
    labels: {
      model: "Model", vae: "VAE", mode: "Mode", film_emulsion: "Film Emulsion",
      film_strength: "Film Strength", contrast: "Contrast", exposure: "Exposure",
      temperature: "Temperature", tint: "Tint", saturation: "Saturation",
      start_step: "Start Step", end_step: "End Step", "Anti-AI": "Anti-AI",
      antiAI_space: "Anti-AI Space", cache_mode: "Cache Mode", "Soft Focus": "Soft Focus",
      Texture: "Texture", "Films Atlas": "Films Atlas", report: "Report",
    },
    options: {
      "Film Emulsions": "Film Emulsions", "Films Atlas": "Films Atlas",
      use_cache: "Use Cache", recalibrate: "Recalibrate",
      "1×1 / stride 1": "1×1 / stride 1", "Legacy 2×2 / stride 2": "Legacy 2×2 / stride 2",
      "2×2 / stride 1": "2×2 / stride 1", "3×3 / stride 3": "3×3 / stride 3",
      "3×3 / stride 2": "3×3 / stride 2", "3×3 / stride 1": "3×3 / stride 1",
      "4×4 / stride 2": "4×4 / stride 2",
    },
    tooltips: {
      mode: "Choose the look source. Film Emulsions uses a built-in stock; Films Atlas uses the connected LCS_DESC mapping. These paths are alternatives, not a blend.",
      film_emulsion: "Select a built-in film response. Neutral is the identity reference. This choice does not select or change the connected VAE.",
      film_strength: "Sets the selected emulsion or Atlas response. 0 is an exact bypass, 50 is 1.0×, and 100 reaches the shared 2.0× maximum. Anti-AI, Soft Focus and Texture are separate stages.",
      contrast: "Changes variation in calibrated latent lightness after the stock tone curve. 0 is neutral; −100 maps to 0.50× and +100 to 1.50×. It does not directly adjust decoded RGB pixels.",
      exposure: "Offsets calibrated latent lightness. Negative values darken and positive values brighten; stronger settings ease into a calibrated shadow toe or highlight shoulder. 0 is neutral.",
      temperature: "Moves latent chroma along this VAE's measured cool-to-warm axis. It is not a white-balance operation on decoded RGB pixels. 0 is neutral.",
      tint: "Moves latent chroma along a VAE-measured green-to-magenta axis, orthogonalized against Temperature to reduce cross-coupling. It does not tint decoded RGB pixels directly.",
      saturation: "Scales chroma around the neutral axis after the emulsion's own tone-dependent response. 0 is 1.00×, −100 is 0.50× and +100 is 1.50×. Hue direction is not rotated.",
      start_step: "First inclusive sampler step where the post-CFG denoised prediction may be modified. The step is resolved from the sigma schedule; the node passes through unchanged if that schedule cannot be identified.",
      end_step: "Last inclusive sampler step where the post-CFG denoised prediction may be modified. Each selected callback applies the full response, so interventions can accumulate. Must be greater than or equal to Start Step.",
      "Anti-AI": "Controls calibrated source normalization before the film response. 0 is an exact bypass and 100 applies the full measured correction. It operates in the VAE-calibrated LCS color subspace and preserves the orthogonal latent residual.",
      antiAI_space: "Selects the patch size and stride used only by Anti-AI source compensation. Smaller strides can overlap; overlapping correction is coverage-normalized. This does not change the film transform geometry or detail profiles.",
      cache_mode: "Use Cache reuses valid VAE-fingerprint-matched profiles and creates missing or invalid ones. Recalibrate rebuilds the color profile and any dependent detail stages requested by Soft Focus or Texture. Detail calibration is skipped when both are 0.",
      "Soft Focus": "Applies the connected VAE's calibrated negative Soft Focus response independently of Texture. It displaces denoised latents along a measured frequency direction and uses decoder-measured tonal compensation when available. It does not blur decoded RGB or add grain.",
      Texture: "Enhances existing latent detail across calibrated microtexture, fine-detail and medium-structure bands. It modulates existing information; it does not inject random noise, synthesize grain or recreate missing detail.",
      "Films Atlas": "Connect a built-in Atlas, an external LCS_DESC source, or the Film Atlas output from Zuanfilm Atlas Switch. Set Mode to Films Atlas. Atlas selection and connection provenance remain separate from the descriptor payload.",
    },
  },
  zh: {
    language: "语言",
    reset: "↺  重置控件",
    resetTitle: "恢复 Emulsion 的中性基准。不会更改 Model、VAE 或 Films Atlas 连接。",
    resetAria: "将 Zuanfilm Emulsion 控件重置为中性基准",
    tagline: "经 VAE 校准的潜空间胶片响应",
    labels: {
      model: "模型", vae: "VAE", mode: "模式", film_emulsion: "胶片乳剂",
      film_strength: "胶片强度", contrast: "对比度", exposure: "曝光",
      temperature: "色温", tint: "色调", saturation: "饱和度",
      start_step: "起始步数", end_step: "结束步数", "Anti-AI": "反 AI 校正",
      antiAI_space: "反 AI 空间", cache_mode: "缓存模式", "Soft Focus": "柔焦",
      Texture: "纹理", "Films Atlas": "胶片图谱", report: "报告",
    },
    options: {
      "Film Emulsions": "胶片乳剂", "Films Atlas": "胶片图谱",
      use_cache: "使用缓存", recalibrate: "重新校准",
      "1×1 / stride 1": "1×1 / 步长 1", "Legacy 2×2 / stride 2": "旧版 2×2 / 步长 2",
      "2×2 / stride 1": "2×2 / 步长 1", "3×3 / stride 3": "3×3 / 步长 3",
      "3×3 / stride 2": "3×3 / 步长 2", "3×3 / stride 1": "3×3 / 步长 1",
      "4×4 / stride 2": "4×4 / 步长 2",
    },
    tooltips: {
      mode: "选择外观来源。胶片乳剂模式使用内置胶片；胶片图谱模式使用连接的 LCS_DESC 映射。两种路径互斥，不会混合。",
      film_emulsion: "选择内置胶片响应。Neutral 是恒等参考，不会选择或更改已连接的 VAE。",
      film_strength: "设置所选乳剂或图谱响应强度。0 为精确旁路，50 为 1.0×，100 达到全局 2.0× 上限。Anti-AI、柔焦和纹理属于独立阶段。",
      contrast: "在胶片色调曲线之后调整校准潜空间亮度的变化幅度。0 为中性；−100 对应 0.50×，+100 对应 1.50×。不会直接调整解码后的 RGB 像素。",
      exposure: "偏移校准潜空间亮度。负值变暗，正值变亮；较强设置会逐渐启用校准阴影趾部或高光肩部保护。0 为中性。",
      temperature: "沿当前 VAE 测得的冷暖轴移动潜空间色度。这不是对解码 RGB 像素执行的白平衡操作。0 为中性。",
      tint: "沿 VAE 测得的绿—洋红轴移动潜空间色度，并与色温轴正交化以减少串扰。不会直接给解码后的 RGB 像素染色。",
      saturation: "在乳剂自身的色调相关响应之后，围绕中性色轴缩放色度。0 为 1.00×，−100 为 0.50×，+100 为 1.50×。不会旋转色相方向。",
      start_step: "允许修改 CFG 后去噪预测的第一个采样步（包含该步）。步数由 sigma 时间表解析；无法识别时间表时，节点保持原样直通。",
      end_step: "允许修改 CFG 后去噪预测的最后一个采样步（包含该步）。每次选中的回调都会应用完整响应，因此干预可能累积。必须大于或等于起始步数。",
      "Anti-AI": "控制胶片响应之前的校准源归一化。0 为精确旁路，100 应用完整测量校正。它仅作用于 VAE 校准的 LCS 色彩子空间，并保留正交潜空间残差。",
      antiAI_space: "仅为 Anti-AI 源补偿选择图块尺寸和步长。较小步长可产生重叠；重叠校正会按覆盖率归一化。不会改变胶片变换几何或细节配置。",
      cache_mode: "使用缓存会重用指纹匹配且有效的 VAE 配置文件，并创建缺失或无效项。重新校准会重建色彩配置，以及柔焦或纹理所需的依赖细节阶段。两者均为 0 时跳过细节校准。",
      "Soft Focus": "独立于纹理，应用连接 VAE 的校准负向柔焦响应。沿测得的频率方向位移去噪潜变量，并在可用时使用解码器测得的色调补偿。不会模糊解码 RGB，也不会添加颗粒。",
      Texture: "增强校准微纹理、细节和中等结构频段中的现有潜空间细节。它调制已有信息，不注入随机噪声、不合成颗粒，也不重建缺失细节。",
      "Films Atlas": "连接内置图谱、外部 LCS_DESC 来源，或 Zuanfilm Atlas Switch 的 Film Atlas 输出。将模式设为 Films Atlas。图谱选择来源记录与描述符数据相互独立。",
    },
  },
  ja: {
    language: "言語",
    reset: "↺  リセット",
    resetTitle: "Emulsion のニュートラル基準に戻します。Model、VAE、Films Atlas の接続は変更しません。",
    resetAria: "Zuanfilm Emulsion のコントロールをニュートラル基準にリセット",
    tagline: "VAE 校正済み潜在フィルムレスポンス",
    labels: {
      model: "モデル", vae: "VAE", mode: "モード", film_emulsion: "フィルム乳剤",
      film_strength: "フィルム強度", contrast: "コントラスト", exposure: "露出",
      temperature: "色温度", tint: "色かぶり", saturation: "彩度",
      start_step: "開始ステップ", end_step: "終了ステップ", "Anti-AI": "Anti-AI 補正",
      antiAI_space: "Anti-AI 空間", cache_mode: "キャッシュモード", "Soft Focus": "ソフトフォーカス",
      Texture: "テクスチャ", "Films Atlas": "フィルムアトラス", report: "レポート",
    },
    options: {
      "Film Emulsions": "フィルム乳剤", "Films Atlas": "フィルムアトラス",
      use_cache: "キャッシュを使用", recalibrate: "再校正",
      "1×1 / stride 1": "1×1 / ストライド 1", "Legacy 2×2 / stride 2": "旧方式 2×2 / ストライド 2",
      "2×2 / stride 1": "2×2 / ストライド 1", "3×3 / stride 3": "3×3 / ストライド 3",
      "3×3 / stride 2": "3×3 / ストライド 2", "3×3 / stride 1": "3×3 / ストライド 1",
      "4×4 / stride 2": "4×4 / ストライド 2",
    },
    tooltips: {
      mode: "ルックのソースを選択します。Film Emulsions は内蔵フィルムを使用し、Films Atlas は接続された LCS_DESC マッピングを使用します。両者は別経路で、ブレンドされません。",
      film_emulsion: "内蔵フィルムレスポンスを選択します。Neutral は恒等基準です。この選択で接続 VAE が選択・変更されることはありません。",
      film_strength: "選択した乳剤または Atlas の強度を設定します。0 は完全バイパス、50 は 1.0×、100 は共通上限の 2.0×です。Anti-AI、Soft Focus、Texture は独立した処理段階です。",
      contrast: "ストックのトーンカーブ後に、校正済み潜在ライトネスの変化量を調整します。0 はニュートラル、−100 は 0.50×、+100 は 1.50×です。デコード後の RGB ピクセルは直接調整しません。",
      exposure: "校正済み潜在ライトネスをオフセットします。負値は暗く、正値は明るくなります。強い設定では校正済みのシャドウトゥまたはハイライトショルダーが徐々に働きます。0 はニュートラルです。",
      temperature: "この VAE で測定した寒色から暖色への軸に沿って潜在クロマを動かします。デコード RGB に対するホワイトバランス処理ではありません。0 はニュートラルです。",
      tint: "VAE で測定した緑からマゼンタの軸に沿って潜在クロマを動かします。Temperature との干渉を減らすため直交化されています。デコード RGB を直接着色しません。",
      saturation: "乳剤固有の階調依存レスポンス後に、中立軸を中心としてクロマ量を調整します。0 は 1.00×、−100 は 0.50×、+100 は 1.50×です。色相方向は回転しません。",
      start_step: "CFG 後のデノイズ予測を変更できる最初のサンプラーステップです（そのステップを含む）。sigma スケジュールを特定できない場合、ノードは変更せずに通過させます。",
      end_step: "CFG 後のデノイズ予測を変更できる最後のサンプラーステップです（そのステップを含む）。選択された各コールバックで全レスポンスが適用されるため、効果は累積する場合があります。開始ステップ以上に設定してください。",
      "Anti-AI": "フィルムレスポンス前に適用する校正済みソース正規化の強度です。0 は完全バイパス、100 は測定済み補正を全量適用します。VAE 校正済み LCS 色空間内で動作し、直交する潜在残差を保持します。",
      antiAI_space: "Anti-AI ソース補正だけに使用するパッチサイズとストライドを選択します。小さいストライドでは重なりが生じ、補正量はカバレッジで正規化されます。フィルム変換の幾何やディテールプロファイルは変わりません。",
      cache_mode: "Use Cache は VAE フィンガープリントが一致する有効なプロファイルを再利用し、不足・無効なものを作成します。Recalibrate はカラーと、Soft Focus／Texture が必要とする依存ディテール段階を再構築します。両方が 0 の場合、ディテール校正はスキップされます。",
      "Soft Focus": "Texture とは独立して、接続 VAE の校正済みネガティブ Soft Focus レスポンスを適用します。測定された周波数方向に潜在表現を変位させ、利用可能な場合はデコーダー測定の階調補正を行います。デコード RGB をぼかしたり粒子を加えたりしません。",
      Texture: "校正されたマイクロテクスチャ、微細ディテール、中規模構造の帯域にある既存の潜在ディテールを強調します。既存情報を調整するだけで、ランダムノイズや粒子を注入せず、失われたディテールも再生成しません。",
      "Films Atlas": "内蔵 Atlas、外部 LCS_DESC ソース、または Zuanfilm Atlas Switch の Film Atlas 出力を接続します。Mode を Films Atlas に設定してください。Atlas の選択履歴はディスクリプター本体とは別に保持されます。",
    },
  },
  es: {
    language: "Idioma",
    reset: "↺  Restablecer",
    resetTitle: "Restablece la base neutra de Emulsion. No modifica las conexiones de Model, VAE ni Films Atlas.",
    resetAria: "Restablecer los controles de Zuanfilm Emulsion a la base neutra",
    tagline: "RESPUESTA FÍLMICA LATENTE CALIBRADA POR VAE",
    labels: {
      model: "Modelo", vae: "VAE", mode: "Modo", film_emulsion: "Emulsión de película",
      film_strength: "Intensidad de película", contrast: "Contraste", exposure: "Exposición",
      temperature: "Temperatura", tint: "Matiz", saturation: "Saturación",
      start_step: "Paso inicial", end_step: "Paso final", "Anti-AI": "Anti-AI",
      antiAI_space: "Espacio Anti-AI", cache_mode: "Modo de caché", "Soft Focus": "Enfoque suave",
      Texture: "Textura", "Films Atlas": "Atlas de películas", report: "Informe",
    },
    options: {
      "Film Emulsions": "Emulsiones de película", "Films Atlas": "Atlas de películas",
      use_cache: "Usar caché", recalibrate: "Recalibrar",
      "1×1 / stride 1": "1×1 / paso 1", "Legacy 2×2 / stride 2": "Heredado 2×2 / paso 2",
      "2×2 / stride 1": "2×2 / paso 1", "3×3 / stride 3": "3×3 / paso 3",
      "3×3 / stride 2": "3×3 / paso 2", "3×3 / stride 1": "3×3 / paso 1",
      "4×4 / stride 2": "4×4 / paso 2",
    },
    tooltips: {
      mode: "Elige la fuente del look. Film Emulsions usa una película integrada; Films Atlas usa el mapeo LCS_DESC conectado. Son rutas alternativas, no una mezcla.",
      film_emulsion: "Selecciona una respuesta de película integrada. Neutral es la referencia identidad. Esta elección no selecciona ni cambia el VAE conectado.",
      film_strength: "Define la intensidad de la emulsión o respuesta Atlas. 0 es bypass exacto, 50 equivale a 1,0× y 100 alcanza el máximo global de 2,0×. Anti-AI, Soft Focus y Texture son etapas independientes.",
      contrast: "Ajusta la variación de luminosidad latente calibrada después de la curva tonal de la película. 0 es neutro; −100 equivale a 0,50× y +100 a 1,50×. No modifica directamente los píxeles RGB decodificados.",
      exposure: "Desplaza la luminosidad latente calibrada. Los valores negativos oscurecen y los positivos aclaran; los ajustes intensos activan gradualmente una protección calibrada de sombras o altas luces. 0 es neutro.",
      temperature: "Desplaza el croma latente por el eje frío-cálido medido para este VAE. No es un balance de blancos aplicado a píxeles RGB decodificados. 0 es neutro.",
      tint: "Desplaza el croma latente por un eje verde-magenta medido por el VAE y ortogonalizado respecto a Temperature para reducir interferencias. No tiñe directamente el RGB decodificado.",
      saturation: "Escala el croma alrededor del eje neutro después de la respuesta tonal propia de la emulsión. 0 = 1,00×, −100 = 0,50× y +100 = 1,50×. No rota la dirección del matiz.",
      start_step: "Primer paso inclusivo del sampler en el que puede modificarse la predicción desruidizada posterior a CFG. Se determina mediante el calendario sigma; si no puede identificarse, el nodo deja pasar la señal sin cambios.",
      end_step: "Último paso inclusivo del sampler en el que puede modificarse la predicción posterior a CFG. Cada callback seleccionado aplica la respuesta completa, por lo que las intervenciones pueden acumularse. Debe ser mayor o igual que Start Step.",
      "Anti-AI": "Controla la normalización de fuente calibrada antes de la respuesta de película. 0 es bypass exacto y 100 aplica toda la corrección medida. Actúa en el subespacio de color LCS calibrado para el VAE y conserva el residuo latente ortogonal.",
      antiAI_space: "Selecciona el tamaño de parche y el paso usados únicamente por la compensación de fuente Anti-AI. Los pasos menores pueden crear solapamiento; las correcciones se normalizan por cobertura. No cambia la geometría de la transformación de película ni los perfiles de detalle.",
      cache_mode: "Usar caché reutiliza perfiles válidos que coinciden con la huella del VAE y crea los que falten o no sean válidos. Recalibrar reconstruye el perfil de color y las etapas de detalle requeridas por Soft Focus o Texture. Si ambos están en 0, se omite la calibración de detalle.",
      "Soft Focus": "Aplica la respuesta negativa Soft Focus calibrada para el VAE conectado, independientemente de Texture. Desplaza el latente en una dirección de frecuencia medida y usa compensación tonal medida por el decodificador cuando está disponible. No desenfoca RGB decodificado ni añade grano.",
      Texture: "Realza el detalle latente existente en bandas calibradas de microtextura, detalle fino y estructura media. Modula información existente: no inyecta ruido aleatorio, no sintetiza grano ni reconstruye detalles ausentes.",
      "Films Atlas": "Conecta una colección Atlas integrada, una fuente LCS_DESC externa o la salida Film Atlas de Zuanfilm Atlas Switch. Configura Mode como Films Atlas. La procedencia de la selección permanece separada del contenido del descriptor.",
    },
  },
  pt: {
    language: "Idioma",
    reset: "↺  Redefinir",
    resetTitle: "Restaura a base neutra do Emulsion. Não altera as conexões de Model, VAE ou Films Atlas.",
    resetAria: "Redefinir os controles do Zuanfilm Emulsion para a base neutra",
    tagline: "RESPOSTA FÍLMICA LATENTE CALIBRADA POR VAE",
    labels: {
      model: "Modelo", vae: "VAE", mode: "Modo", film_emulsion: "Emulsão de filme",
      film_strength: "Intensidade do filme", contrast: "Contraste", exposure: "Exposição",
      temperature: "Temperatura", tint: "Matiz", saturation: "Saturação",
      start_step: "Etapa inicial", end_step: "Etapa final", "Anti-AI": "Anti-AI",
      antiAI_space: "Espaço Anti-AI", cache_mode: "Modo de cache", "Soft Focus": "Foco suave",
      Texture: "Textura", "Films Atlas": "Atlas de filmes", report: "Relatório",
    },
    options: {
      "Film Emulsions": "Emulsões de filme", "Films Atlas": "Atlas de filmes",
      use_cache: "Usar cache", recalibrate: "Recalibrar",
      "1×1 / stride 1": "1×1 / passo 1", "Legacy 2×2 / stride 2": "Legado 2×2 / passo 2",
      "2×2 / stride 1": "2×2 / passo 1", "3×3 / stride 3": "3×3 / passo 3",
      "3×3 / stride 2": "3×3 / passo 2", "3×3 / stride 1": "3×3 / passo 1",
      "4×4 / stride 2": "4×4 / passo 2",
    },
    tooltips: {
      mode: "Escolhe a origem do look. Film Emulsions usa um filme integrado; Films Atlas usa o mapeamento LCS_DESC conectado. São caminhos alternativos, não uma mistura.",
      film_emulsion: "Seleciona uma resposta de filme integrada. Neutral é a referência identidade. Esta escolha não seleciona nem altera o VAE conectado.",
      film_strength: "Define a intensidade da emulsão ou resposta Atlas. 0 é bypass exato, 50 equivale a 1,0× e 100 atinge o máximo global de 2,0×. Anti-AI, Soft Focus e Texture são etapas independentes.",
      contrast: "Ajusta a variação da luminosidade latente calibrada após a curva tonal do filme. 0 é neutro; −100 equivale a 0,50× e +100 a 1,50×. Não ajusta diretamente os pixels RGB decodificados.",
      exposure: "Desloca a luminosidade latente calibrada. Valores negativos escurecem e positivos clareiam; ajustes mais fortes ativam gradualmente uma proteção calibrada para sombras ou realces. 0 é neutro.",
      temperature: "Move o croma latente pelo eixo frio-quente medido para este VAE. Não é uma operação de balanço de branco nos pixels RGB decodificados. 0 é neutro.",
      tint: "Move o croma latente pelo eixo verde-magenta medido pelo VAE e ortogonalizado em relação a Temperature para reduzir interferências. Não colore diretamente o RGB decodificado.",
      saturation: "Escala o croma em torno do eixo neutro após a resposta tonal própria da emulsão. 0 = 1,00×, −100 = 0,50× e +100 = 1,50×. Não gira a direção do matiz.",
      start_step: "Primeira etapa inclusiva do sampler em que a previsão pós-CFG pode ser modificada. A etapa é determinada pelo cronograma sigma; se ele não puder ser identificado, o nó mantém a passagem sem alterações.",
      end_step: "Última etapa inclusiva do sampler em que a previsão pós-CFG pode ser modificada. Cada callback selecionado aplica a resposta completa, portanto as intervenções podem se acumular. Deve ser maior ou igual a Start Step.",
      "Anti-AI": "Controla a normalização de origem calibrada antes da resposta do filme. 0 é bypass exato e 100 aplica toda a correção medida. Atua no subespaço de cor LCS calibrado para o VAE e preserva o resíduo latente ortogonal.",
      antiAI_space: "Seleciona o tamanho do bloco e o passo usados somente pela compensação de origem Anti-AI. Passos menores podem criar sobreposição; as correções são normalizadas pela cobertura. Não altera a geometria da transformação do filme nem os perfis de detalhe.",
      cache_mode: "Usar cache reutiliza perfis válidos compatíveis com a impressão digital do VAE e cria os ausentes ou inválidos. Recalibrar reconstrói o perfil de cor e as etapas de detalhe exigidas por Soft Focus ou Texture. Se ambos forem 0, a calibração de detalhe é ignorada.",
      "Soft Focus": "Aplica a resposta negativa Soft Focus calibrada para o VAE conectado, independentemente de Texture. Desloca o latente numa direção de frequência medida e usa compensação tonal medida pelo decodificador quando disponível. Não desfoca RGB decodificado nem adiciona grão.",
      Texture: "Realça detalhes latentes existentes nas bandas calibradas de microtextura, detalhe fino e estrutura média. Modula informações existentes; não injeta ruído aleatório, não sintetiza grão nem recria detalhes ausentes.",
      "Films Atlas": "Conecte uma coleção Atlas integrada, uma fonte LCS_DESC externa ou a saída Film Atlas do Zuanfilm Atlas Switch. Defina Mode como Films Atlas. A proveniência da seleção permanece separada do conteúdo do descritor.",
    },
  },
  fr: {
    language: "Langue",
    reset: "↺  Réinitialiser",
    resetTitle: "Restaure la base neutre d’Emulsion. Les connexions Model, VAE et Films Atlas restent inchangées.",
    resetAria: "Réinitialiser les contrôles de Zuanfilm Emulsion sur la base neutre",
    tagline: "RÉPONSE FILMIQUE LATENTE ÉTALONNÉE PAR VAE",
    labels: {
      model: "Modèle", vae: "VAE", mode: "Mode", film_emulsion: "Émulsion film",
      film_strength: "Intensité du film", contrast: "Contraste", exposure: "Exposition",
      temperature: "Température", tint: "Teinte", saturation: "Saturation",
      start_step: "Étape de début", end_step: "Étape de fin", "Anti-AI": "Anti-AI",
      antiAI_space: "Espace Anti-AI", cache_mode: "Mode de cache", "Soft Focus": "Mise au point douce",
      Texture: "Texture", "Films Atlas": "Atlas de films", report: "Rapport",
    },
    options: {
      "Film Emulsions": "Émulsions film", "Films Atlas": "Atlas de films",
      use_cache: "Utiliser le cache", recalibrate: "Réétalonner",
      "1×1 / stride 1": "1×1 / pas 1", "Legacy 2×2 / stride 2": "Ancien 2×2 / pas 2",
      "2×2 / stride 1": "2×2 / pas 1", "3×3 / stride 3": "3×3 / pas 3",
      "3×3 / stride 2": "3×3 / pas 2", "3×3 / stride 1": "3×3 / pas 1",
      "4×4 / stride 2": "4×4 / pas 2",
    },
    tooltips: {
      mode: "Choisit la source du rendu. Film Emulsions utilise un film intégré ; Films Atlas utilise le mapping LCS_DESC connecté. Ces voies sont alternatives et ne sont pas mélangées.",
      film_emulsion: "Sélectionne une réponse film intégrée. Neutral est la référence identité. Ce choix ne sélectionne ni ne modifie le VAE connecté.",
      film_strength: "Définit l’intensité de l’émulsion ou de la réponse Atlas. 0 est un bypass exact, 50 vaut 1,0× et 100 atteint le maximum commun de 2,0×. Anti-AI, Soft Focus et Texture sont des étapes distinctes.",
      contrast: "Ajuste la variation de luminosité latente étalonnée après la courbe tonale du film. 0 est neutre ; −100 vaut 0,50× et +100 vaut 1,50×. Les pixels RGB décodés ne sont pas ajustés directement.",
      exposure: "Décale la luminosité latente étalonnée. Les valeurs négatives assombrissent et les positives éclaircissent ; les réglages élevés activent progressivement une protection étalonnée des ombres ou des hautes lumières. 0 est neutre.",
      temperature: "Déplace le chroma latent sur l’axe froid-chaud mesuré pour ce VAE. Il ne s’agit pas d’une balance des blancs appliquée aux pixels RGB décodés. 0 est neutre.",
      tint: "Déplace le chroma latent sur un axe vert-magenta mesuré par le VAE et orthogonalisé par rapport à Temperature pour réduire les interactions. Ne teinte pas directement le RGB décodé.",
      saturation: "Met à l’échelle le chroma autour de l’axe neutre après la réponse tonale propre à l’émulsion. 0 = 1,00×, −100 = 0,50× et +100 = 1,50×. La direction de teinte n’est pas tournée.",
      start_step: "Première étape inclusive du sampler où la prédiction débruitée après CFG peut être modifiée. L’étape est déterminée à partir du calendrier sigma ; si celui-ci ne peut être identifié, le nœud laisse passer le signal sans modification.",
      end_step: "Dernière étape inclusive du sampler où la prédiction après CFG peut être modifiée. Chaque callback sélectionné applique la réponse complète ; les interventions peuvent donc s’accumuler. Doit être supérieur ou égal à Start Step.",
      "Anti-AI": "Contrôle la normalisation de source étalonnée avant la réponse film. 0 est un bypass exact et 100 applique toute la correction mesurée. Elle agit dans le sous-espace couleur LCS étalonné pour le VAE et préserve le résidu latent orthogonal.",
      antiAI_space: "Sélectionne la taille de patch et le pas utilisés uniquement par la compensation de source Anti-AI. Des pas plus petits peuvent créer un chevauchement ; les corrections sont normalisées par couverture. La géométrie film et les profils de détail ne changent pas.",
      cache_mode: "Utiliser le cache réemploie les profils valides correspondant à l’empreinte du VAE et crée ceux qui manquent ou sont invalides. Réétalonner reconstruit le profil couleur et les étapes de détail requises par Soft Focus ou Texture. Si les deux valent 0, l’étalonnage des détails est ignoré.",
      "Soft Focus": "Applique la réponse négative Soft Focus étalonnée pour le VAE connecté, indépendamment de Texture. Le latent est déplacé dans une direction fréquentielle mesurée, avec compensation tonale mesurée par le décodeur lorsqu’elle est disponible. Ne floute pas le RGB décodé et n’ajoute pas de grain.",
      Texture: "Renforce les détails latents existants dans les bandes étalonnées de microtexture, de détail fin et de structure moyenne. Elle module l’information existante ; elle n’injecte pas de bruit aléatoire, ne synthétise pas de grain et ne recrée pas les détails absents.",
      "Films Atlas": "Connectez une collection Atlas intégrée, une source LCS_DESC externe ou la sortie Film Atlas de Zuanfilm Atlas Switch. Réglez Mode sur Films Atlas. La provenance de sélection reste distincte du contenu du descripteur.",
    },
  },
  ru: {
    language: "Язык",
    reset: "↺  Сбросить",
    resetTitle: "Восстановить нейтральную базу Emulsion. Подключения Model, VAE и Films Atlas не изменяются.",
    resetAria: "Сбросить настройки Zuanfilm Emulsion к нейтральной базе",
    tagline: "ОТКАЛИБРОВАННЫЙ VAE ЛАТЕНТНЫЙ ПЛЁНОЧНЫЙ ОТКЛИК",
    labels: {
      model: "Модель", vae: "VAE", mode: "Режим", film_emulsion: "Фотоэмульсия",
      film_strength: "Сила плёнки", contrast: "Контраст", exposure: "Экспозиция",
      temperature: "Температура", tint: "Оттенок", saturation: "Насыщенность",
      start_step: "Начальный шаг", end_step: "Конечный шаг", "Anti-AI": "Anti-AI",
      antiAI_space: "Пространство Anti-AI", cache_mode: "Режим кэша", "Soft Focus": "Мягкий фокус",
      Texture: "Текстура", "Films Atlas": "Атлас плёнок", report: "Отчёт",
    },
    options: {
      "Film Emulsions": "Фотоэмульсии", "Films Atlas": "Атлас плёнок",
      use_cache: "Использовать кэш", recalibrate: "Перекалибровать",
      "1×1 / stride 1": "1×1 / шаг 1", "Legacy 2×2 / stride 2": "Устаревший 2×2 / шаг 2",
      "2×2 / stride 1": "2×2 / шаг 1", "3×3 / stride 3": "3×3 / шаг 3",
      "3×3 / stride 2": "3×3 / шаг 2", "3×3 / stride 1": "3×3 / шаг 1",
      "4×4 / stride 2": "4×4 / шаг 2",
    },
    tooltips: {
      mode: "Выберите источник образа. Film Emulsions использует встроенную плёнку; Films Atlas — подключённое отображение LCS_DESC. Это альтернативные пути, они не смешиваются.",
      film_emulsion: "Выберите встроенный плёночный отклик. Neutral — эталон тождественного преобразования. Этот выбор не выбирает и не меняет подключённый VAE.",
      film_strength: "Задаёт силу выбранной эмульсии или отклика Atlas. 0 — точный обход, 50 — 1,0×, 100 — общий максимум 2,0×. Anti-AI, Soft Focus и Texture являются отдельными этапами.",
      contrast: "Изменяет разброс калиброванной латентной яркости после тоновой кривой плёнки. 0 — нейтрально; −100 соответствует 0,50×, +100 — 1,50×. Декодированные RGB-пиксели напрямую не меняются.",
      exposure: "Смещает калиброванную латентную яркость. Отрицательные значения затемняют, положительные осветляют; при сильных настройках постепенно включается калиброванная защита теней или светов. 0 — нейтрально.",
      temperature: "Сдвигает латентную цветность по измеренной для этого VAE оси холодный—тёплый. Это не баланс белого для декодированных RGB-пикселей. 0 — нейтрально.",
      tint: "Сдвигает латентную цветность по измеренной VAE оси зелёный—пурпурный, ортогонализированной относительно Temperature для уменьшения взаимного влияния. Не окрашивает декодированный RGB напрямую.",
      saturation: "Масштабирует цветность относительно нейтральной оси после собственной тонозависимой реакции эмульсии. 0 = 1,00×, −100 = 0,50×, +100 = 1,50×. Направление оттенка не вращается.",
      start_step: "Первый включительный шаг сэмплера, на котором можно изменить предсказание после CFG. Шаг определяется по расписанию sigma; если расписание нельзя распознать, узел передаёт данные без изменений.",
      end_step: "Последний включительный шаг сэмплера, на котором можно изменить предсказание после CFG. Каждый выбранный callback применяет полный отклик, поэтому воздействия могут накапливаться. Значение должно быть не меньше Start Step.",
      "Anti-AI": "Управляет калиброванной нормализацией источника перед плёночным откликом. 0 — точный обход, 100 — полная измеренная коррекция. Работает в откалиброванном для VAE цветовом подпространстве LCS и сохраняет ортогональный латентный остаток.",
      antiAI_space: "Выбирает размер патча и шаг только для компенсации источника Anti-AI. Меньшие шаги могут создавать перекрытия; коррекции нормализуются по покрытию. Геометрия плёночного преобразования и профили детализации не меняются.",
      cache_mode: "Использовать кэш — повторно применять действительные профили с совпадающим отпечатком VAE и создавать отсутствующие или недействительные. Перекалибровать — перестроить цветовой профиль и зависимые этапы детализации, необходимые для Soft Focus или Texture. Если оба равны 0, калибровка деталей пропускается.",
      "Soft Focus": "Независимо от Texture применяет откалиброванный отрицательный отклик Soft Focus для подключённого VAE. Латент смещается вдоль измеренного частотного направления; при наличии применяется тоновая компенсация, измеренная декодером. RGB не размывается и зерно не добавляется.",
      Texture: "Усиливает существующие латентные детали в откалиброванных диапазонах микротекстуры, мелких деталей и средней структуры. Модулирует существующую информацию, не добавляя случайный шум или зерно и не восстанавливая отсутствующие детали.",
      "Films Atlas": "Подключите встроенную коллекцию Atlas, внешний источник LCS_DESC или выход Film Atlas из Zuanfilm Atlas Switch. Установите Mode в Films Atlas. Происхождение выбора Atlas хранится отдельно от содержимого дескриптора.",
    },
  },
  de: {
    language: "Sprache",
    reset: "↺  Zurücksetzen",
    resetTitle: "Stellt die neutrale Emulsion-Basis wieder her. Verbindungen zu Model, VAE und Films Atlas bleiben unverändert.",
    resetAria: "Zuanfilm-Emulsion-Regler auf die neutrale Basis zurücksetzen",
    tagline: "VAE-KALIBRIERTE LATENTE FILMCHARAKTERISTIK",
    labels: {
      model: "Modell", vae: "VAE", mode: "Modus", film_emulsion: "Filmemulsion",
      film_strength: "Filmstärke", contrast: "Kontrast", exposure: "Belichtung",
      temperature: "Temperatur", tint: "Farbton", saturation: "Sättigung",
      start_step: "Startschritt", end_step: "Endschritt", "Anti-AI": "Anti-AI",
      antiAI_space: "Anti-AI-Raum", cache_mode: "Cache-Modus", "Soft Focus": "Weichzeichnung",
      Texture: "Textur", "Films Atlas": "Film-Atlas", report: "Bericht",
    },
    options: {
      "Film Emulsions": "Filmemulsionen", "Films Atlas": "Film-Atlas",
      use_cache: "Cache verwenden", recalibrate: "Neu kalibrieren",
      "1×1 / stride 1": "1×1 / Schritt 1", "Legacy 2×2 / stride 2": "Legacy 2×2 / Schritt 2",
      "2×2 / stride 1": "2×2 / Schritt 1", "3×3 / stride 3": "3×3 / Schritt 3",
      "3×3 / stride 2": "3×3 / Schritt 2", "3×3 / stride 1": "3×3 / Schritt 1",
      "4×4 / stride 2": "4×4 / Schritt 2",
    },
    tooltips: {
      mode: "Wählt die Look-Quelle. Film Emulsions verwendet einen integrierten Filmstock; Films Atlas verwendet das verbundene LCS_DESC-Mapping. Die Wege sind Alternativen und werden nicht gemischt.",
      film_emulsion: "Wählt eine integrierte Filmantwort. Neutral ist die Identitätsreferenz. Diese Auswahl wählt oder ändert nicht das verbundene VAE.",
      film_strength: "Legt die Stärke der Emulsion oder Atlas-Antwort fest. 0 ist eine exakte Umgehung, 50 entspricht 1,0× und 100 erreicht das gemeinsame Maximum von 2,0×. Anti-AI, Soft Focus und Texture sind getrennte Stufen.",
      contrast: "Passt die Variation der kalibrierten latenten Helligkeit nach der Tonkurve des Filmstocks an. 0 ist neutral; −100 entspricht 0,50× und +100 1,50×. Dekodierte RGB-Pixel werden nicht direkt verändert.",
      exposure: "Verschiebt die kalibrierte latente Helligkeit. Negative Werte dunkeln ab, positive hellen auf; stärkere Werte aktivieren allmählich einen kalibrierten Schattenfuß oder eine Highlight-Schulter. 0 ist neutral.",
      temperature: "Verschiebt latentes Chroma entlang der für dieses VAE gemessenen Kalt-Warm-Achse. Dies ist kein Weißabgleich der dekodierten RGB-Pixel. 0 ist neutral.",
      tint: "Verschiebt latentes Chroma entlang einer vom VAE gemessenen Grün-Magenta-Achse, die zur Temperature-Achse orthogonalisiert wurde, um Wechselwirkungen zu reduzieren. Dekodiertes RGB wird nicht direkt eingefärbt.",
      saturation: "Skaliert Chroma um die neutrale Achse nach der eigenen tonwertabhängigen Emulsionsantwort. 0 = 1,00×, −100 = 0,50× und +100 = 1,50×. Die Farbtonrichtung wird nicht gedreht.",
      start_step: "Erster einschließlich gezählter Sampler-Schritt, in dem die Post-CFG-Entrauschungsvorhersage geändert werden darf. Der Schritt wird aus dem Sigma-Zeitplan ermittelt; ist dieser nicht identifizierbar, bleibt das Signal unverändert.",
      end_step: "Letzter einschließlich gezählter Sampler-Schritt, in dem die Post-CFG-Vorhersage geändert werden darf. Jeder ausgewählte Callback wendet die vollständige Antwort an, sodass Eingriffe sich summieren können. Muss mindestens Start Step entsprechen.",
      "Anti-AI": "Steuert die kalibrierte Quellnormalisierung vor der Filmantwort. 0 ist eine exakte Umgehung, 100 wendet die vollständige gemessene Korrektur an. Sie wirkt im VAE-kalibrierten LCS-Farbraum und erhält den orthogonalen latenten Rest.",
      antiAI_space: "Wählt Patchgröße und Schrittweite ausschließlich für die Anti-AI-Quellkompensation. Kleinere Schritte können Überlappungen erzeugen; Korrekturen werden anhand der Abdeckung normalisiert. Filmtransformationsgeometrie und Detailprofile bleiben unverändert.",
      cache_mode: "Cache verwenden nutzt gültige Profile mit passendem VAE-Fingerabdruck erneut und erstellt fehlende oder ungültige Profile. Neu kalibrieren erstellt das Farbprofil und die von Soft Focus oder Texture benötigten Detailstufen neu. Sind beide 0, wird die Detailkalibrierung übersprungen.",
      "Soft Focus": "Wendet unabhängig von Texture die kalibrierte negative Soft-Focus-Antwort des verbundenen VAE an. Das Latent wird entlang einer gemessenen Frequenzrichtung verschoben; falls verfügbar, folgt eine vom Decoder gemessene Tonwertkompensation. Kein Weichzeichnen des dekodierten RGB und kein zusätzliches Korn.",
      Texture: "Verstärkt vorhandene latente Details in kalibrierten Mikrotextur-, Feindetail- und Mittelstruktur-Bändern. Bestehende Informationen werden moduliert; es wird kein Zufallsrauschen oder Korn eingespeist und es werden keine fehlenden Details rekonstruiert.",
      "Films Atlas": "Verbinde eine integrierte Atlas-Sammlung, eine externe LCS_DESC-Quelle oder den Film-Atlas-Ausgang von Zuanfilm Atlas Switch. Setze Mode auf Films Atlas. Die Herkunft der Atlas-Auswahl bleibt vom Deskriptorinhalt getrennt.",
    },
  },
  hi: {
    language: "भाषा",
    reset: "↺  रीसेट",
    resetTitle: "Emulsion की न्यूट्रल आधार स्थिति बहाल करें। Model, VAE और Films Atlas कनेक्शन नहीं बदलेंगे।",
    resetAria: "Zuanfilm Emulsion नियंत्रणों को न्यूट्रल आधार पर रीसेट करें",
    tagline: "VAE-कैलिब्रेटेड लैटेंट फिल्म प्रतिक्रिया",
    labels: {
      model: "मॉडल", vae: "VAE", mode: "मोड", film_emulsion: "फिल्म इमल्शन",
      film_strength: "फिल्म तीव्रता", contrast: "कॉन्ट्रास्ट", exposure: "एक्सपोज़र",
      temperature: "तापमान", tint: "टिंट", saturation: "संतृप्ति",
      start_step: "प्रारंभिक चरण", end_step: "अंतिम चरण", "Anti-AI": "Anti-AI",
      antiAI_space: "Anti-AI स्पेस", cache_mode: "कैश मोड", "Soft Focus": "सॉफ्ट फोकस",
      Texture: "टेक्सचर", "Films Atlas": "फिल्म एटलस", report: "रिपोर्ट",
    },
    options: {
      "Film Emulsions": "फिल्म इमल्शन", "Films Atlas": "फिल्म एटलस",
      use_cache: "कैश उपयोग करें", recalibrate: "पुनः कैलिब्रेट करें",
      "1×1 / stride 1": "1×1 / स्ट्राइड 1", "Legacy 2×2 / stride 2": "पुराना 2×2 / स्ट्राइड 2",
      "2×2 / stride 1": "2×2 / स्ट्राइड 1", "3×3 / stride 3": "3×3 / स्ट्राइड 3",
      "3×3 / stride 2": "3×3 / स्ट्राइड 2", "3×3 / stride 1": "3×3 / स्ट्राइड 1",
      "4×4 / stride 2": "4×4 / स्ट्राइड 2",
    },
    tooltips: {
      mode: "लुक का स्रोत चुनें। Film Emulsions अंतर्निहित फिल्म स्टॉक का उपयोग करता है; Films Atlas जुड़े हुए LCS_DESC मैपिंग का उपयोग करता है। ये वैकल्पिक रास्ते हैं, मिश्रण नहीं।",
      film_emulsion: "अंतर्निहित फिल्म प्रतिक्रिया चुनें। Neutral पहचान संदर्भ है। यह विकल्प जुड़े हुए VAE को चुनता या बदलता नहीं है।",
      film_strength: "चयनित इमल्शन या Atlas प्रतिक्रिया की तीव्रता तय करता है। 0 सटीक बायपास, 50 = 1.0× और 100 साझा 2.0× अधिकतम है। Anti-AI, Soft Focus और Texture अलग चरण हैं।",
      contrast: "फिल्म टोन कर्व के बाद कैलिब्रेटेड लैटेंट लाइटनेस के बदलाव को समायोजित करता है। 0 न्यूट्रल है; −100 = 0.50× और +100 = 1.50×। डिकोड किए गए RGB पिक्सेल सीधे नहीं बदलते।",
      exposure: "कैलिब्रेटेड लैटेंट लाइटनेस को ऑफसेट करता है। ऋणात्मक मान गहरा और धनात्मक मान उजला करते हैं; अधिक सेटिंग पर छाया या हाइलाइट सुरक्षा धीरे-धीरे सक्रिय होती है। 0 न्यूट्रल है।",
      temperature: "इस VAE के मापे गए ठंडे-गर्म अक्ष पर लैटेंट क्रोमा बदलता है। यह डिकोड किए गए RGB पिक्सेल का व्हाइट-बैलेंस ऑपरेशन नहीं है। 0 न्यूट्रल है।",
      tint: "VAE द्वारा मापे गए हरे-मैजेंटा अक्ष पर लैटेंट क्रोमा बदलता है। Temperature से क्रॉस-कपलिंग घटाने के लिए यह अक्ष ऑर्थोगोनल है। डिकोड किए गए RGB को सीधे रंगता नहीं है।",
      saturation: "इमल्शन की अपनी टोन-आधारित प्रतिक्रिया के बाद न्यूट्रल अक्ष के आसपास क्रोमा स्केल करता है। 0 = 1.00×, −100 = 0.50× और +100 = 1.50×। ह्यू दिशा नहीं घूमती।",
      start_step: "वह पहला समावेशी sampler चरण जहाँ CFG के बाद की denoised prediction बदली जा सकती है। चरण sigma schedule से निर्धारित होता है; शेड्यूल की पहचान न होने पर नोड बिना बदलाव के पास करता है।",
      end_step: "वह अंतिम समावेशी sampler चरण जहाँ CFG के बाद की prediction बदली जा सकती है। हर चुना हुआ callback पूरी प्रतिक्रिया लागू करता है, इसलिए प्रभाव जुड़ सकते हैं। यह Start Step से कम नहीं होना चाहिए।",
      "Anti-AI": "फिल्म प्रतिक्रिया से पहले लागू कैलिब्रेटेड स्रोत-नॉर्मलाइज़ेशन की तीव्रता नियंत्रित करता है। 0 सटीक बायपास है और 100 पूरी मापी गई correction लागू करता है। यह VAE-कैलिब्रेटेड LCS रंग उप-स्थान में काम करता है और ऑर्थोगोनल latent residual को सुरक्षित रखता है।",
      antiAI_space: "केवल Anti-AI स्रोत-कम्पेन्सेशन के लिए patch आकार और stride चुनता है। छोटे stride पर overlap हो सकता है; correction coverage के अनुसार normalize होती है। फिल्म transform geometry और detail profiles नहीं बदलते।",
      cache_mode: "Use Cache समान VAE fingerprint वाले वैध profiles पुनः उपयोग करता है और अनुपस्थित या अमान्य profiles बनाता है। Recalibrate color profile तथा Soft Focus या Texture द्वारा माँगे गए dependent detail चरण फिर बनाता है। दोनों 0 हों तो detail calibration छोड़ दी जाती है।",
      "Soft Focus": "Texture से स्वतंत्र होकर जुड़े VAE की calibrated negative Soft Focus प्रतिक्रिया लागू करता है। Latent को मापी गई frequency दिशा में स्थानांतरित करता है और उपलब्ध होने पर decoder-मापी tonal compensation लगाता है। डिकोड RGB को blur नहीं करता और grain नहीं जोड़ता।",
      Texture: "कैलिब्रेटेड microtexture, fine-detail और medium-structure bands में मौजूद latent detail बढ़ाता है। यह मौजूदा जानकारी को modulate करता है; random noise या grain नहीं जोड़ता और गायब detail दोबारा नहीं बनाता।",
      "Films Atlas": "अंतर्निहित Atlas collection, बाहरी LCS_DESC source या Zuanfilm Atlas Switch का Film Atlas output कनेक्ट करें। Mode को Films Atlas पर सेट करें। चयन की provenance descriptor सामग्री से अलग रहती है।",
    },
  },
  ar: {
    language: "اللغة",
    reset: "↺  إعادة ضبط",
    resetTitle: "استعادة خط الأساس المحايد لـ Emulsion. لن تتغير توصيلات Model أو VAE أو Films Atlas.",
    resetAria: "إعادة عناصر تحكم Zuanfilm Emulsion إلى خط الأساس المحايد",
    tagline: "استجابة فيلم كامنة معايرة بواسطة VAE",
    labels: {
      model: "النموذج", vae: "VAE", mode: "الوضع", film_emulsion: "مستحلب الفيلم",
      film_strength: "قوة الفيلم", contrast: "التباين", exposure: "التعريض",
      temperature: "درجة الحرارة", tint: "الصبغة", saturation: "التشبع",
      start_step: "خطوة البداية", end_step: "خطوة النهاية", "Anti-AI": "Anti-AI",
      antiAI_space: "مساحة Anti-AI", cache_mode: "وضع ذاكرة التخزين", "Soft Focus": "تركيز ناعم",
      Texture: "الملمس", "Films Atlas": "أطلس الأفلام", report: "التقرير",
    },
    options: {
      "Film Emulsions": "مستحلبات الفيلم", "Films Atlas": "أطلس الأفلام",
      use_cache: "استخدام الذاكرة المؤقتة", recalibrate: "إعادة المعايرة",
      "1×1 / stride 1": "1×1 / خطوة 1", "Legacy 2×2 / stride 2": "قديم 2×2 / خطوة 2",
      "2×2 / stride 1": "2×2 / خطوة 1", "3×3 / stride 3": "3×3 / خطوة 3",
      "3×3 / stride 2": "3×3 / خطوة 2", "3×3 / stride 1": "3×3 / خطوة 1",
      "4×4 / stride 2": "4×4 / خطوة 2",
    },
    tooltips: {
      mode: "اختر مصدر المظهر. يستخدم Film Emulsions مخزون فيلم مدمجًا، بينما يستخدم Films Atlas تعيين LCS_DESC المتصل. المساران بديلان ولا يتم مزجهما.",
      film_emulsion: "اختر استجابة فيلم مدمجة. Neutral هو مرجع الهوية. لا يحدد هذا الاختيار VAE المتصل ولا يغيّره.",
      film_strength: "يضبط قوة استجابة المستحلب أو Atlas المحددة. القيمة 0 تجاوز دقيق، و50 تعادل 1.0×، و100 تبلغ الحد العام 2.0×. مراحل Anti-AI وSoft Focus وTexture مستقلة.",
      contrast: "يضبط تباين الإضاءة الكامنة المعايرة بعد منحنى درجات الفيلم. القيمة 0 محايدة؛ −100 تعادل 0.50× و+100 تعادل 1.50×. لا يعدّل وحدات RGB المفكوكة مباشرة.",
      exposure: "يزحزح الإضاءة الكامنة المعايرة. القيم السالبة تجعل الصورة أغمق والموجبة تجعلها أفتح؛ وتفعّل الإعدادات الأقوى حماية معايرة للظلال أو الإضاءات تدريجيًا. القيمة 0 محايدة.",
      temperature: "ينقل الكروما الكامن على محور بارد-دافئ مقاس لهذا الـ VAE. هذه ليست عملية توازن أبيض على وحدات RGB المفكوكة. القيمة 0 محايدة.",
      tint: "ينقل الكروما الكامن على محور أخضر-أرجواني قاسه VAE وجُعل متعامدًا مع Temperature لتقليل التداخل. لا يلوّن RGB المفكوك مباشرة.",
      saturation: "يضبط مقدار الكروما حول المحور المحايد بعد استجابة المستحلب المعتمدة على الدرجات. 0 = 1.00×، و−100 = 0.50×، و+100 = 1.50×. لا يدوّر اتجاه اللون.",
      start_step: "أول خطوة شاملة في sampler يمكن عندها تعديل التنبؤ منزوع الضوضاء بعد CFG. تُستنتج الخطوة من جدول sigma؛ وإذا تعذّر تحديده يمرّر العقد البيانات دون تغيير.",
      end_step: "آخر خطوة شاملة في sampler يمكن عندها تعديل التنبؤ بعد CFG. يطبّق كل callback محدد الاستجابة كاملة، لذلك قد تتراكم التدخلات. يجب أن تكون القيمة أكبر من Start Step أو مساوية لها.",
      "Anti-AI": "يتحكم في تطبيع المصدر المعاير قبل استجابة الفيلم. القيمة 0 تجاوز دقيق و100 تطبق التصحيح المقاس بالكامل. يعمل داخل فضاء ألوان LCS المعاير للـ VAE ويحافظ على المتبقي الكامن المتعامد.",
      antiAI_space: "يحدد حجم الرقعة والخطوة المستخدمين فقط لتعويض مصدر Anti-AI. قد تنشأ تداخلات عند استخدام خطوات أصغر، وتُطبّع التصحيحات حسب التغطية. لا يغيّر ذلك هندسة تحويل الفيلم أو ملفات تعريف التفاصيل.",
      cache_mode: "يعيد Use Cache استخدام الملفات الصالحة المطابقة لبصمة VAE وينشئ المفقود أو غير الصالح. يعيد Recalibrate بناء ملف اللون ومراحل التفاصيل التابعة التي يتطلبها Soft Focus أو Texture. تُتخطى معايرة التفاصيل عندما تكون القيمتان 0.",
      "Soft Focus": "يطبق استجابة Soft Focus السلبية المعايرة للـ VAE المتصل بشكل مستقل عن Texture. يزيح التمثيل الكامن على اتجاه ترددي مقاس ويطبق تعويضًا نغميًا مقاسًا من المفكك عند توفره. لا يطمس RGB المفكوك ولا يضيف حبيبات.",
      Texture: "يعزز التفاصيل الكامنة الموجودة ضمن نطاقات الملمس الدقيق والتفاصيل الدقيقة والبنية المتوسطة المعايرة. يعدّل المعلومات الموجودة؛ ولا يحقن ضوضاء عشوائية أو يصنع حبيبات أو يعيد إنشاء تفاصيل مفقودة.",
      "Films Atlas": "صِل مجموعة Atlas مدمجة أو مصدر LCS_DESC خارجيًا أو مخرج Film Atlas من Zuanfilm Atlas Switch. اضبط Mode على Films Atlas. يظل مصدر اختيار Atlas منفصلًا عن محتوى الواصف.",
    },
  },
});

export function normalizeEmulsionLanguage(code) {
  const value = String(code || "").trim().replace(/_/g, "-").toLowerCase().split("-")[0];
  return Object.prototype.hasOwnProperty.call(MESSAGES, value) ? value : "en";
}

export function getEmulsionMessages(code) {
  return MESSAGES[normalizeEmulsionLanguage(code)] || MESSAGES.en;
}

export function loadEmulsionLanguage() {
  try {
    if (typeof localStorage !== "undefined") {
      return normalizeEmulsionLanguage(localStorage.getItem(EMULSION_LANGUAGE_STORAGE_KEY) || "en");
    }
  } catch (_) {
    // Storage can be disabled by the host; English remains a safe session default.
  }
  return "en";
}

export function saveEmulsionLanguage(code) {
  const language = normalizeEmulsionLanguage(code);
  try {
    if (typeof localStorage !== "undefined") localStorage.setItem(EMULSION_LANGUAGE_STORAGE_KEY, language);
  } catch (_) {
    // The selected locale still applies to active nodes for this session.
  }
  return language;
}

export function emulsionOptionLabel(widgetName, value, code) {
  const translation = getEmulsionMessages(code);
  const canonical = String(value ?? "");
  if (widgetName === "film_emulsion") return canonical;
  if (widgetName === "mode" || widgetName === "cache_mode" || widgetName === "antiAI_space") {
    return translation.options[canonical] || canonical;
  }
  return canonical;
}

export function isEmulsionGeometryValue(value) {
  return GEOMETRY_VALUES.includes(String(value ?? ""));
}
