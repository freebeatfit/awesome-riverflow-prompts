#!/usr/bin/env python3
import argparse
import re
from html import escape
from pathlib import Path

try:
    from .sync import CATEGORIES, ROOT, read_local, write_if_changed
except ImportError:
    from sync import CATEGORIES, ROOT, read_local, write_if_changed

PAGE_URL = "https://freebeat.ai/ai-image-generator?model=gpt-image-2.6-sunburst&utm_source=github&utm_medium=awesome&utm_campaign=riverflow-2-7"
REPO = "https://github.com/freebeatfit/awesome-riverflow-prompts"
SISTER_REPO = "https://github.com/freebeatfit/awesome-gpt-image-2-prompts"
README_LIMIT = 512_000

HERO_IDS = (
    "riverflow-27-0",
    "riverflow-27-2",
    "riverflow-26-2",
    "riverflow-25-2",
    "fb-orig-02-citrus-soda-bottle",
    "fb-orig-04-bakery-menu",
    "fb-orig-15-transparent-plant-cutout",
    "fb-orig-21-portrait-red-coat",
    "fb-orig-26-glasshouse-interior",
)

LABELS = {
    "en": {
        "language": "English",
        "sister": "Looking for GPT Image 2 prompts? See the sister repo: [Awesome GPT Image 2 Prompts]({sister}).",
        "counts": "{total} prompts ({published} published with previews · {originals} Freebeat originals), updated daily",
        "make": "Try Freebeat AI Image Generator",
        "intro": "**Riverflow V2.7 Pro** is Sourceful's image model for text-to-image generation and image editing, on sale on OpenRouter since December 21, 2026. It takes up to **10 reference images**, outputs up to **4K**, and supports transparent backgrounds.\n\nThis is a free collection of verified Riverflow prompts and Freebeat original starter prompts for packaging, posters, logos, badges, labels, menus, transparent cut-outs, product photography, precise edits, and multi-reference compositions. Riverflow is coming to Freebeat. Until then, the links open Freebeat's image generator on GPT-Image 2.6 Sunburst.",
        "comparison": "README vs. Freebeat one-click tool",
        "columns": ("This README", "Freebeat one-click tool"),
        "rows": (("Workflow", "Copy a prompt and paste it into your own client or API", "Open the browser studio and generate in one click"), ("Inputs", "Manage text prompts and reference uploads by hand", "Use text-to-image and image editing in one workspace"), ("Sizing", "Set dimensions or ratios in your own request", "Choose a common format without writing parameters"), ("Video & music", "Still images only", "Turn finished stills into video with sound or a beat-synced music video"), ("Current model", "Riverflow prompt reference library", "GPT-Image 2.6 Sunburst is available while Riverflow is coming to Freebeat")),
        "contents": "Contents",
        "categories": ("Precise Edits", "Multi-Image Composition", "Typography & Layouts", "Product & Branding", "Cut-outs & Packaging", "Editorial & Portraits", "Cinematic Scenes", "Landscapes & Interiors", "More"),
        "prompt": "Prompt", "full_prompt": "Read the full prompt", "try_it": "Try it on Freebeat", "original_badge": "Freebeat original · starter", "t2i_badge": "text-to-image", "edit_badge_one": "edit · 1 ref", "edit_badge_many": "edit · {n} refs", "version": "Riverflow", "skill": "Install as a skill", "skill_text": "Use these Riverflow prompts in Claude Code or Codex.", "add": "Add a prompt", "issue": "Submit an issue", "pull_request": "Open a pull request", "star": "Star this repo to find it again.", "credits": "Credits", "credit_text": "Published prompts and preview images belong to the creators and launch pages linked on each entry. Freebeat original starter prompts are MIT-licensed.", "more_prefix": "Sister repo: ",
    },
    "zh-CN": {
        "language": "简体中文", "sister": "在找 GPT Image 2 提示词？请查看姊妹仓库：[Awesome GPT Image 2 Prompts]({sister})。", "counts": "共收录 {total} 条提示词（{published} 条公开发布含预览图 · {originals} 条 Freebeat 原创），每日更新", "make": "打开 Freebeat AI 图像生成器", "intro": "**Riverflow V2.7 Pro** 是 Sourceful 的图像模型，文生图和图片编辑合在一个模型里，2026 年 12 月 21 日起在 OpenRouter 提供。最多支持 **10 张参考图**，最高输出 **4K**，支持透明背景。\n\n这里收录已核实的 Riverflow 提示词，以及 Freebeat 原创入门提示词，覆盖包装、海报、logo、徽章、标签、菜单、透明背景抠图、产品图、精准局部编辑和多参考图合成。Riverflow 即将加入 Freebeat。在此之前，链接会打开使用 GPT-Image 2.6 Sunburst 的 Freebeat 图像生成器。", "comparison": "README 手动复制 vs. Freebeat 一键工具", "columns": ("本 README", "Freebeat 一键工具"), "rows": (("使用方式", "复制提示词，自行粘贴到客户端或 API", "浏览器直接打开，一键出图"), ("输入支持", "手动准备提示词与参考图上传", "同一工作台内完成文生图与图片编辑"), ("画面尺寸", "在自己的请求里指定尺寸或比例", "无需手写参数即可选择常用格式"), ("视频与音乐", "仅限静态图片", "可将成图继续生成有声视频或踩点音乐视频"), ("当前模型", "Riverflow 提示词参考库", "Riverflow 加入前，Freebeat 使用 GPT-Image 2.6 Sunburst")), "contents": "目录", "categories": ("精准局部编辑", "多图合成", "字体排版与版式", "产品与品牌", "透明抠图与包装", "杂志感与人像", "电影感场景", "风景与室内空间", "更多"), "prompt": "提示词", "full_prompt": "阅读完整提示词", "try_it": "在 Freebeat 试做", "original_badge": "Freebeat original · starter", "t2i_badge": "文生图", "edit_badge_one": "编辑 · 1 张参考图", "edit_badge_many": "编辑 · {n} 张参考图", "version": "Riverflow", "skill": "安装为技能", "skill_text": "在 Claude Code 或 Codex 中直接调用这些 Riverflow 提示词。", "add": "提交提示词", "issue": "提交 Issue", "pull_request": "发起 Pull Request", "star": "给仓库点个 Star，下次直接找到。", "credits": "鸣谢", "credit_text": "公开发布的提示词与预览图归每条目链接的创作者和发布页面所有。Freebeat 原创入门提示词采用 MIT 许可。", "more_prefix": "姊妹仓库：",
    },
    "ja": {
        "language": "日本語", "sister": "GPT Image 2 のプロンプトをお探しですか？姉妹リポジトリ：[Awesome GPT Image 2 Prompts]({sister})", "counts": "全 {total} 件（公開事例 {published} 件・プレビュー付き ／ Freebeat オリジナル {originals} 件）、毎日更新", "make": "Freebeat AI 画像ジェネレーターを開く", "intro": "**Riverflow V2.7 Pro** は Sourceful の画像モデルです。画像生成と画像編集を一つのモデルで行い、2026 年 12 月 21 日から OpenRouter で提供されています。参照画像は最大 **10 枚**、出力は最大 **4K**、透明背景にも対応します。\n\n検証済みの Riverflow プロンプトと、パッケージ、ポスター、ロゴ、バッジ、ラベル、メニュー、透明切り抜き、商品写真、精密編集、複数参照合成向けの Freebeat オリジナルプロンプトを収録しています。Riverflow は Freebeat に近日追加予定です。それまではリンク先で GPT-Image 2.6 Sunburst の画像ジェネレーターが開きます。", "comparison": "README と Freebeat ワンクリックツールの比較", "columns": ("この README", "Freebeat ワンクリックツール"), "rows": (("作業フロー", "プロンプトをコピーして別ツールや API に貼り付け", "ブラウザで開いてワンクリック生成"), ("入力", "テキストと参照画像を手動で管理", "一つの画面で画像生成と編集"), ("サイズ設定", "リクエストでサイズや比率を指定", "パラメータなしで主要フォーマットを選択"), ("動画・音楽", "静止画のみ", "画像を音声付き動画やビート同期 MV に展開"), ("現在のモデル", "Riverflow プロンプト集", "Riverflow の追加まで GPT-Image 2.6 Sunburst を使用")), "contents": "目次", "categories": ("精密な画像編集", "複数画像の合成", "タイポグラフィ・レイアウト", "プロダクト・ブランド", "透明切り抜き・パッケージ", "エディトリアル・ポートレート", "シネマティックシーン", "風景・インテリア", "その他"), "prompt": "プロンプト", "full_prompt": "プロンプト全文を見る", "try_it": "Freebeat で試す", "original_badge": "Freebeat original · starter", "t2i_badge": "text-to-image", "edit_badge_one": "edit · 1 ref", "edit_badge_many": "edit · {n} refs", "version": "Riverflow", "skill": "スキルとしてインストール", "skill_text": "Claude Code や Codex で Riverflow プロンプトを使えます。", "add": "プロンプトを追加", "issue": "Issue を作成", "pull_request": "プルリクエストを作成", "star": "また見つけられるようにスターを付けてください。", "credits": "クレジット", "credit_text": "公開プロンプトとプレビュー画像の権利は各項目にリンクした作成者と公開元に帰属します。Freebeat オリジナルプロンプトは MIT ライセンスです。", "more_prefix": "姉妹リポジトリ: ",
    },
    "ko": {
        "language": "한국어", "sister": "GPT Image 2 프롬프트를 찾으시나요? 자매 저장소: [Awesome GPT Image 2 Prompts]({sister})", "counts": "총 {total}개 프롬프트(공개 사례 {published}개·미리보기 포함 · Freebeat 오리지널 {originals}개), 매일 업데이트", "make": "Freebeat AI 이미지 생성기 열기", "intro": "**Riverflow V2.7 Pro**는 이미지 생성과 편집을 하나로 처리하는 Sourceful의 이미지 모델로, 2026년 12월 21일부터 OpenRouter에서 제공됩니다. 참조 이미지는 최대 **10장**, 출력은 최대 **4K**이며 투명 배경을 지원합니다.\n\n검증된 Riverflow 프롬프트와 패키지, 포스터, 로고, 배지, 라벨, 메뉴, 투명 배경 컷아웃, 제품 사진, 정밀 편집, 다중 참조 합성을 위한 Freebeat 오리지널 프롬프트를 제공합니다. Riverflow는 Freebeat에 곧 추가됩니다. 그때까지 링크는 GPT-Image 2.6 Sunburst를 사용하는 Freebeat 이미지 생성기를 엽니다.", "comparison": "README vs. Freebeat 원클릭 도구", "columns": ("이 README", "Freebeat 원클릭 도구"), "rows": (("작업 방식", "프롬프트를 복사해 클라이언트나 API에 붙여넣기", "브라우저에서 원클릭 생성"), ("입력", "프롬프트와 참조 이미지 업로드를 직접 관리", "한 공간에서 이미지 생성과 편집"), ("크기·비율", "요청에서 크기나 비율 지정", "파라미터 없이 자주 쓰는 형식 선택"), ("영상·음악", "정지 이미지만 지원", "완성 이미지를 사운드 영상이나 비트 동기화 MV로 확장"), ("현재 모델", "Riverflow 프롬프트 아카이브", "Riverflow 추가 전에는 GPT-Image 2.6 Sunburst 사용")), "contents": "목차", "categories": ("정밀 편집", "다중 이미지 합성", "타이포그래피 및 레이아웃", "제품 및 브랜딩", "투명 배경 컷아웃 및 패키징", "에디토리얼 및 인물", "시네마틱 장면", "풍경 및 인테리어", "기타"), "prompt": "프롬프트", "full_prompt": "전체 프롬프트 보기", "try_it": "Freebeat에서 사용해 보기", "original_badge": "Freebeat original · starter", "t2i_badge": "text-to-image", "edit_badge_one": "edit · 1 ref", "edit_badge_many": "edit · {n} refs", "version": "Riverflow", "skill": "스킬 설치", "skill_text": "Claude Code나 Codex에서 이 Riverflow 프롬프트를 사용하세요.", "add": "프롬프트 추가", "issue": "이슈 등록", "pull_request": "풀 리퀘스트 열기", "star": "다시 찾을 수 있도록 저장소에 별을 남겨 주세요.", "credits": "크레딧", "credit_text": "공개 프롬프트와 미리보기 이미지는 각 항목에 링크된 작성자와 공개 출처에 귀속됩니다. Freebeat 오리지널 starter는 MIT 라이선스입니다.", "more_prefix": "자매 저장소: ",
    },
    "pt": {
        "language": "Português", "sister": "Procurando prompts do GPT Image 2? Veja o repositório irmão: [Awesome GPT Image 2 Prompts]({sister}).", "counts": "{total} prompts ({published} publicados com prévias · {originals} originais Freebeat), atualização diária", "make": "Abrir o gerador de imagens do Freebeat", "intro": "O **Riverflow V2.7 Pro** é o modelo de imagem da Sourceful para gerar imagens a partir de texto e editar imagens, disponível no OpenRouter desde 21 de dezembro de 2026. Aceita até **10 imagens de referência**, gera em até **4K** e oferece fundo transparente.\n\nEsta coleção reúne prompts Riverflow publicados e verificados e prompts originais do Freebeat para embalagens, cartazes, logotipos, selos, rótulos, menus, recortes com fundo transparente, fotos de produtos, edições precisas e composições com várias referências. Riverflow chegará ao Freebeat. Até lá, os links abrem o gerador de imagens do Freebeat com GPT-Image 2.6 Sunburst.", "comparison": "README vs. ferramenta em um clique do Freebeat", "columns": ("Este README", "Ferramenta em um clique do Freebeat"), "rows": (("Fluxo", "Copie o prompt e cole no seu cliente ou API", "Abra no navegador e gere em um clique"), ("Entradas", "Organize prompts e referências manualmente", "Geração e edição no mesmo espaço"), ("Formato", "Defina tamanho ou proporção na sua requisição", "Escolha formatos comuns sem parâmetros"), ("Vídeo e música", "Apenas imagens estáticas", "Transforme a imagem em vídeo com som ou clipe sincronizado"), ("Modelo atual", "Biblioteca de prompts Riverflow", "GPT-Image 2.6 Sunburst até Riverflow chegar ao Freebeat")), "contents": "Índice", "categories": ("Edições precisas", "Composição com múltiplas imagens", "Tipografia e layouts", "Produtos e marcas", "Recortes e embalagens", "Editorial e retratos", "Cenas cinematográficas", "Paisagens e interiores", "Mais"), "prompt": "Prompt", "full_prompt": "Leia o prompt completo", "try_it": "Experimente no Freebeat", "original_badge": "Freebeat original · starter", "t2i_badge": "text-to-image", "edit_badge_one": "edit · 1 ref", "edit_badge_many": "edit · {n} refs", "version": "Riverflow", "skill": "Instale como skill", "skill_text": "Use estes prompts Riverflow no Claude Code ou no Codex.", "add": "Adicione um prompt", "issue": "Abra uma issue", "pull_request": "Abra um pull request", "star": "Dê uma estrela ao repositório para encontrá-lo depois.", "credits": "Créditos", "credit_text": "Os prompts publicados e as prévias pertencem aos criadores e páginas de lançamento citados em cada item. Os starters originais do Freebeat usam licença MIT.", "more_prefix": "Repositório irmão: ",
    },
    "es": {
        "language": "Español", "sister": "¿Buscas prompts de GPT Image 2? Mira el repositorio hermano: [Awesome GPT Image 2 Prompts]({sister}).", "counts": "{total} prompts ({published} publicados con vista previa · {originals} originales de Freebeat), actualización diaria", "make": "Probar el generador de imágenes de Freebeat", "intro": "**Riverflow V2.7 Pro** es el modelo de imagen de Sourceful para generar imágenes a partir de texto y editarlas, disponible en OpenRouter desde el 21 de diciembre de 2026. Admite hasta **10 imágenes de referencia**, genera hasta en **4K** y permite fondos transparentes.\n\nEsta colección reúne prompts Riverflow publicados y verificados y prompts originales de Freebeat para envases, carteles, logotipos, insignias, etiquetas, menús, recortes transparentes, fotografía de producto, ediciones precisas y composiciones con varias referencias. Riverflow llegará a Freebeat. Hasta entonces, los enlaces abren el generador de imágenes de Freebeat con GPT-Image 2.6 Sunburst.", "comparison": "README vs. herramienta en un clic de Freebeat", "columns": ("Este README", "Herramienta en un clic de Freebeat"), "rows": (("Flujo", "Copia el prompt y pégalo en tu cliente o API", "Abre el estudio y genera en un clic"), ("Entradas", "Gestiona texto y referencias manualmente", "Generación y edición en el mismo espacio"), ("Tamaño", "Configura tamaño o proporción en tu petición", "Elige formatos habituales sin parámetros"), ("Vídeo y música", "Solo imagen fija", "Convierte el resultado en vídeo con sonido o sincronizado al ritmo"), ("Modelo actual", "Biblioteca de prompts Riverflow", "GPT-Image 2.6 Sunburst hasta que Riverflow llegue a Freebeat")), "contents": "Índice", "categories": ("Ediciones precisas", "Composición multi-imagen", "Tipografía y maquetación", "Producto y marca", "Recortes y envases", "Editorial y retratos", "Escenas cinematográficas", "Paisajes e interiores", "Más"), "prompt": "Prompt", "full_prompt": "Lee el prompt completo", "try_it": "Pruébalo en Freebeat", "original_badge": "Freebeat original · starter", "t2i_badge": "text-to-image", "edit_badge_one": "edit · 1 ref", "edit_badge_many": "edit · {n} refs", "version": "Riverflow", "skill": "Instala la skill", "skill_text": "Usa estos prompts de Riverflow en Claude Code o Codex.", "add": "Añade un prompt", "issue": "Abre una issue", "pull_request": "Abre un pull request", "star": "Dale una estrella al repositorio para volver a encontrarlo.", "credits": "Créditos", "credit_text": "Los prompts publicados y las vistas previas pertenecen a los creadores y fuentes enlazados en cada entrada. Los starters originales de Freebeat tienen licencia MIT.", "more_prefix": "Repositorio hermano: ",
    },
    "fr": {
        "language": "Français", "sister": "Vous cherchez des prompts GPT Image 2 ? Voir le dépôt frère : [Awesome GPT Image 2 Prompts]({sister}).", "counts": "{total} prompts ({published} publiés avec aperçu · {originals} originaux Freebeat), mis à jour chaque jour", "make": "Essayer le générateur d’images Freebeat", "intro": "**Riverflow V2.7 Pro** est le modèle d’image de Sourceful pour la génération à partir de texte et la retouche, disponible sur OpenRouter depuis le 21 décembre 2026. Il accepte jusqu’à **10 images de référence**, produit des images jusqu’en **4K** et gère les fonds transparents.\n\nCette collection réunit des prompts Riverflow publiés et vérifiés ainsi que des prompts originaux Freebeat pour emballages, affiches, logos, badges, étiquettes, menus, découpes transparentes, photos de produits, retouches précises et compositions multi-références. Riverflow arrivera sur Freebeat. D’ici là, les liens ouvrent le générateur d’images Freebeat avec GPT-Image 2.6 Sunburst.", "comparison": "README vs outil en un clic Freebeat", "columns": ("Ce README", "Outil en un clic Freebeat"), "rows": (("Flux", "Copiez le prompt dans votre client ou API", "Ouvrez le studio et générez en un clic"), ("Entrées", "Gérez textes et références manuellement", "Génération et édition dans le même espace"), ("Format", "Définissez taille ou ratio dans la requête", "Choisissez les formats courants sans paramètres"), ("Vidéo et musique", "Image fixe uniquement", "Transformez l’image en vidéo sonorisée ou calée sur le rythme"), ("Modèle actuel", "Bibliothèque de prompts Riverflow", "GPT-Image 2.6 Sunburst jusqu’à l’arrivée de Riverflow sur Freebeat")), "contents": "Sommaire", "categories": ("Éditions précises", "Composition multi-images", "Typographie et mises en page", "Produit et marque", "Découpes et emballages", "Éditorial et portraits", "Scènes cinématographiques", "Paysages et intérieurs", "Autres"), "prompt": "Prompt", "full_prompt": "Lire le prompt complet", "try_it": "Essayer sur Freebeat", "original_badge": "Freebeat original · starter", "t2i_badge": "text-to-image", "edit_badge_one": "edit · 1 ref", "edit_badge_many": "edit · {n} refs", "version": "Riverflow", "skill": "Installer comme skill", "skill_text": "Utilisez ces prompts Riverflow dans Claude Code ou Codex.", "add": "Ajouter un prompt", "issue": "Ouvrir une issue", "pull_request": "Ouvrir une pull request", "star": "Ajoutez une étoile au dépôt pour le retrouver.", "credits": "Crédits", "credit_text": "Les prompts publiés et aperçus appartiennent aux créateurs et sources cités sur chaque entrée. Les starters originaux Freebeat sont sous licence MIT.", "more_prefix": "Dépôt frère : ",
    },
    "de": {
        "language": "Deutsch", "sister": "Suchst du Prompts für GPT Image 2? Siehe das Schwester-Repository: [Awesome GPT Image 2 Prompts]({sister}).", "counts": "{total} Prompts ({published} veröffentlicht mit Vorschau · {originals} Freebeat-Originale), täglich aktualisiert", "make": "Freebeat AI-Bildgenerator öffnen", "intro": "**Riverflow V2.7 Pro** ist das Bildmodell von Sourceful für Bildgenerierung aus Text und Bildbearbeitung, seit dem 21. Dezember 2026 auf OpenRouter verfügbar. Es verarbeitet bis zu **10 Referenzbilder**, liefert bis zu **4K** und unterstützt transparente Hintergründe.\n\nDiese Sammlung verbindet verifizierte veröffentlichte Riverflow-Prompts mit Freebeat-Originalen für Verpackungen, Poster, Logos, Abzeichen, Etiketten, Menüs, transparente Freisteller, Produktfotos, präzise Edits und Kompositionen mit mehreren Referenzen. Riverflow kommt bald zu Freebeat. Bis dahin öffnen die Links den Freebeat-Bildgenerator mit GPT-Image 2.6 Sunburst.", "comparison": "README vs. Freebeat Ein-Klick-Tool", "columns": ("Dieses README", "Freebeat Ein-Klick-Tool"), "rows": (("Ablauf", "Prompt kopieren und in eigenen Client oder API einfügen", "Im Browser öffnen und mit einem Klick generieren"), ("Eingaben", "Prompts und Referenzen manuell verwalten", "Generierung und Bearbeitung an einem Ort"), ("Format", "Größe oder Seitenverhältnis in der Anfrage angeben", "Gängige Formate ohne Parameter wählen"), ("Video & Musik", "Nur Standbilder", "Bilder in Videos mit Ton oder taktsynchrone Clips verwandeln"), ("Aktuelles Modell", "Riverflow-Prompt-Referenz", "GPT-Image 2.6 Sunburst, bis Riverflow zu Freebeat kommt")), "contents": "Inhalt", "categories": ("Präzise Bildbearbeitung", "Multi-Image-Komposition", "Typografie & Layouts", "Produkt & Marke", "Freisteller & Verpackung", "Editorial & Porträts", "Kinematische Szenen", "Landschaften & Interieur", "Mehr"), "prompt": "Prompt", "full_prompt": "Ganzen Prompt lesen", "try_it": "In Freebeat ausprobieren", "original_badge": "Freebeat original · starter", "t2i_badge": "text-to-image", "edit_badge_one": "edit · 1 ref", "edit_badge_many": "edit · {n} refs", "version": "Riverflow", "skill": "Als Skill installieren", "skill_text": "Nutze diese Riverflow-Prompts in Claude Code oder Codex.", "add": "Prompt hinzufügen", "issue": "Issue erstellen", "pull_request": "Pull Request öffnen", "star": "Gib dem Repository einen Stern, damit du es wiederfindest.", "credits": "Danksagung", "credit_text": "Veröffentlichte Prompts und Vorschaubilder gehören den verlinkten Kreativen und Quellen. Freebeat-Original-Starter stehen unter MIT-Lizenz.", "more_prefix": "Schwester-Repo: ",
    },
}


def freebeat_url(entry):
    return f"{PAGE_URL}&prompt_id={entry['id']}"


def readme_path(language):
    return Path("README.md" if language == "en" else f"README.{language}.md")


def version_rank(entry):
    match = re.search(r"\d+(?:\.\d+)?", entry.get("model_version", ""))
    return float(match.group()) if match else 0.0


def rank(entry):
    return (1 if entry.get("source_type") == "original" else 0, -version_rank(entry), -entry.get("likes", 0), entry["id"])


def code_block(prompt):
    longest = max((len(run) for run in re.findall(r"`+", prompt)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{prompt}\n{fence}"


def image_link(entry, width, prefix=""):
    preview = entry.get("preview") or ""
    if not preview:
        return ""
    url = escape(freebeat_url(entry), quote=True)
    title = escape(entry["title"], quote=True)
    return f'<a href="{url}"><img src="{prefix}{preview}" width="{width}" alt="{title}" title="{title}"></a>'


def mode_tag(entry, labels):
    if (entry.get("mode") or "text-to-image").lower() == "edit":
        refs = int(entry.get("ref_count") or 0)
        return f"`{labels['edit_badge_one'] if refs <= 1 else labels['edit_badge_many'].format(n=refs)}`"
    return f"`{labels['t2i_badge']}`"


def hero(grouped):
    by_id = {e["id"]: e for group in grouped.values() for e in group}
    picks = [by_id[item] for item in HERO_IDS if item in by_id and by_id[item].get("preview")]
    chosen = {e["id"] for e in picks}
    extras = sorted((e for e in by_id.values() if e.get("preview") and e["id"] not in chosen), key=rank)
    return (picks + extras)[:9]


def render_entry(entry, labels, compact, prefix=""):
    is_original = entry.get("source_type") == "original"
    version = entry.get("model_version") or "2.7 Pro"
    meta = [f"**{labels['original_badge']}**" if is_original else f"[@{escape(entry['creator'])}]({entry['post_url']})", f"**{labels['version']} {escape(version)}**", mode_tag(entry, labels), f"**[{labels['try_it']} →]({freebeat_url(entry)})**"]
    lines = [f'<a id="{entry["id"]}"></a>', f"### {escape(entry['title'])}", ""]
    img = image_link(entry, 260, prefix)
    if img:
        lines += [img, ""]
    lines += [" · ".join(meta), "", "<details>", f"<summary>{labels['prompt']}</summary>", "", code_block("\n".join(entry["prompt"].splitlines()[:3])[:250] + "…" if compact else entry["prompt"]), ""]
    if compact:
        lines += [f"[{labels['full_prompt']}](prompts/{entry['category']}.md#{entry['id']})", ""]
    lines += ["</details>", ""]
    return "\n".join(lines)


def render_readme(language, grouped, compact):
    labels = LABELS[language]
    entries = [entry for group in grouped.values() for entry in group]
    published_count = sum(1 for e in entries if e.get("source_type") != "original")
    original_count = len(entries) - published_count
    names = dict(zip(CATEGORIES, labels["categories"], strict=True))
    language_row = " | ".join(f"**{labels['language']}**" if code == language else f"[{other['language']}]({readme_path(code)})" for code, other in LABELS.items())
    lines = [language_row, "", "# Awesome Riverflow Prompts", "", labels["sister"].format(sister=SISTER_REPO), ""]
    images = hero(grouped)
    for start in range(0, len(images), 3):
        lines.append(f'<p align="center">{" ".join(image_link(e, 240) for e in images[start:start + 3])}</p>')
    lines += ["", f"**{labels['counts'].format(total=len(entries), published=published_count, originals=original_count)}**", "", f"**[▶ {labels['make']} →]({PAGE_URL})**", "", labels["intro"], "", f"## {labels['comparison']}", "", f"|  | {labels['columns'][0]} | {labels['columns'][1]} |", "| --- | --- | --- |"]
    lines.extend(f"| **{aspect}** | {copy} | {click} |" for aspect, copy, click in labels["rows"])
    lines += ["", f"## {labels['contents']}", ""]
    lines.extend(f"- [{names[key]}](#{key}) ({len(group)})" for key, group in grouped.items() if group)
    lines += [f"- [{labels['skill']}](#install-as-a-skill)", f"- [{labels['add']}](#add-a-prompt)", ""]
    for key, group in grouped.items():
        if group:
            lines += [f'<a id="{key}"></a>', f"## {names[key]}", ""]
            lines.extend(render_entry(entry, labels, compact) for entry in group)
    lines += ['<a id="install-as-a-skill"></a>', f"## {labels['skill']}", "", f"{labels['skill_text']} [SKILL.md](SKILL.md)", "", '<a id="add-a-prompt"></a>', f"## {labels['add']}", "", f"[{labels['issue']}]({REPO}/issues/new?template=add-a-prompt.yml) · [{labels['pull_request']}]({REPO}/compare)", "", f"★ **{labels['star']}**", "", f"## {labels['credits']}", "", labels["credit_text"], "", f"{labels['more_prefix']}[Awesome GPT Image 2 Prompts]({SISTER_REPO})", "", "[MIT](LICENSE)", ""]
    return "\n".join(lines)


def render_all(entries):
    grouped = {category: [] for category in CATEGORIES}
    for entry in sorted(entries, key=rank):
        grouped.setdefault(entry.get("category", "more"), grouped["more"] if "more" in grouped else []).append(entry)
    pages = {readme_path(lang): render_readme(lang, grouped, compact=False) for lang in LABELS}
    if all(len(page.encode("utf-8")) < README_LIMIT for page in pages.values()):
        return pages
    pages = {readme_path(lang): render_readme(lang, grouped, compact=True) for lang in LABELS}
    if any(len(page.encode("utf-8")) >= README_LIMIT for page in pages.values()):
        raise ValueError("README exceeds the 512 KB limit even with prompt excerpts")
    return pages


def main():
    parser = argparse.ArgumentParser(description="Generate the localized Riverflow prompt galleries.")
    parser.add_argument("--check", action="store_true", help="Fail if generated Markdown is stale.")
    args = parser.parse_args()
    entries = read_local(ROOT / "data/prompts.json", None)
    if entries is None:
        parser.error("data/prompts.json is missing; run scripts/sync.py first")
    stale = []
    for name, page in render_all(entries).items():
        path = ROOT / name
        expected = page.encode("utf-8")
        if args.check:
            if not path.exists() or path.read_bytes() != expected:
                stale.append(str(name))
        else:
            write_if_changed(path, expected)
    if stale:
        print("Stale files: " + ", ".join(stale))
        return 1
    print("README and category pages are current." if args.check else "Generated README and category pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
