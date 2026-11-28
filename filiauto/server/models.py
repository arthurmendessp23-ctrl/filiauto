"""Validated commercial and operational commands."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, AwareDatetime, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CSVMapping(Command):
    mapping: dict[str,int] = Field(max_length=16)
    locale: Literal['pt-BR','en-US'] = 'pt-BR'
    as_of: AwareDatetime | None = None


class SupportTicket(Command):
    subject: Text
    category: Literal['offers','integrations','arts','account','other'] = 'other'
    message: str = Field(min_length=3,max_length=3000)
    request_key: str = Field(pattern=r'^[a-f0-9]{32}$')


class SupportReply(Command):
    message: str = Field(min_length=3,max_length=3000)
    expected_revision: int = Field(ge=1)
    request_key: str = Field(pattern=r'^[a-f0-9]{32}$')
    status: Literal['open','waiting_customer','resolved','closed'] | None = None


class SupportStatus(Command):
    status: Literal['resolved','closed','open']
    expected_revision: int = Field(ge=1)


class AdminNotice(Command):
    title: Text
    message: str = Field(min_length=3,max_length=500)
    request_key: str = Field(pattern=r'^[a-f0-9]{32}$')


class Reason(Command):
    reason: str = Field(min_length=3, max_length=300)


class ClientChange(Reason):
    status: Literal["active", "suspended"]
    plan_id: str | None = Field(default=None, max_length=80)
    trial_days: int | None = Field(default=None, ge=0, le=365)
    features: dict[str, bool] = Field(default_factory=dict, max_length=32)
    limits: dict[str, int] = Field(default_factory=dict, max_length=32)
    override_days: int | None = Field(default=None, ge=0, le=365)


class NewClient(Command):
    name: Text
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class Plan(Command):
    access_type: Literal['paid','free'] = 'paid'
    name: Text
    description: str = Field(default='',max_length=240)
    monthly_cents: int | None = Field(default=None, ge=0, le=100000000)
    annual_cents: int | None = Field(default=None, ge=0, le=100000000)
    benefits: list[Text] = Field(default_factory=list, max_length=30)
    features: dict[str, bool] = Field(default_factory=dict, max_length=20)
    limits: dict[str, int] = Field(default_factory=dict, max_length=32)
    trial_days: int = Field(default=0, ge=0, le=365)
    active: bool = True


class Invite(Command):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    role: Literal["operator", "reader"] = "operator"


class RoleChange(Command):
    role: Literal["operator", "reader"]
    active: bool = True


class MfaCode(Command):
    code: str = Field(pattern=r"^\d{6}$")


class Claim(Command):
    token: str = Field(min_length=32, max_length=120)


class ConfirmClaim(MfaCode, Claim):
    pass


class Integration(Command):
    provider: Literal["shopee", "openai", "gemini"]
    app_id: str = Field(default="", max_length=100)
    secret: str = Field(min_length=1, max_length=2048)


class ProductLookup(Command):
    url: str = Field(min_length=10, max_length=2000)


ArtColor = Annotated[str, StringConstraints(pattern=r'^#[0-9a-fA-F]{6}$')]


class StudioColors(Command):
    primary: ArtColor = '#8B37F7'
    secondary: ArtColor = '#B846FD'
    accent: ArtColor = '#FFD540'
    background: ArtColor = '#11071D'
    title: ArtColor = '#FFFFFF'
    price: ArtColor = '#FFD540'
    button: ArtColor = '#FFD540'
    border: ArtColor = '#C26EFF'


class StudioStyle(Command):
    model: Literal['impacto', 'premium', 'relampago', 'moderno'] = 'impacto'
    colors: StudioColors = Field(default_factory=StudioColors)
    font: Literal['padrao','serif','condensada'] = 'padrao'
    price_style: Literal['destaque','cartao'] = 'destaque'
    cta: str = Field(default='Confira a oferta', min_length=1, max_length=42)
    link_mode: Literal['cta','visible','qr'] = 'cta'
    show_previous: bool = True
    badge: bool = True
    decoration: bool = True
    shadow: bool = True
    glow: bool = True
    show_brand: bool = True
    price_from: bool = False


class ArtConfig(Command):
    family: Literal['vitrine_moderna','oferta_relampago','premium_minimalista','eletronicos','moda_beleza'] = 'vitrine_moderna'
    product_scale: float = Field(default=1,ge=.5,le=1,allow_inf_nan=False)
    product_x: float = Field(default=.5,ge=0,le=1,allow_inf_nan=False)
    product_y: float = Field(default=.5,ge=0,le=1,allow_inf_nan=False)
    price_position: Literal['auto','top','bottom','left','right'] = 'auto'
    background: Literal['adaptable','soft','contrast'] = 'adaptable'
    studio: StudioStyle | None = None


class PromotionalConditions(Command):
    previous_price_cents: int | None = Field(default=None,ge=1,le=100000000)
    coupon_code: str = Field(default='',max_length=30,pattern=r'^[a-zA-Z0-9_-]*$')
    confirmed: bool = False

    @model_validator(mode='after')
    def confirmation(self):
        if (self.previous_price_cents or self.coupon_code) and not self.confirmed:
            raise ValueError('Confirme que o preço anterior e o cupom foram conferidos por você.')
        return self


class CompositionPreferences(Command):
    config: ArtConfig = Field(default_factory=ArtConfig)
    expected_revision: int = Field(ge=0)


class Draft(Command):
    maximum_price_cents: int | None = Field(default=None,ge=1,le=100000000)
    description: str | None = Field(default=None,max_length=2000)
    pending_id: str | None = None
    art_config: ArtConfig = Field(default_factory=ArtConfig)
    art_template_id: str | None = None
    message_template_id: str | None = None
    conditions: PromotionalConditions = Field(default_factory=PromotionalConditions)
    commission_cents: int | None = Field(default=None,ge=0,le=100000000)
    rate_percent: float | None = Field(default=None,ge=0,le=100,allow_inf_nan=False)
    rating: float | None = Field(default=None,ge=0,le=5,allow_inf_nan=False)
    sales: int | None = Field(default=None,ge=0,le=1000000000)
    discount_percent: float | None = Field(default=None,ge=0,le=100,allow_inf_nan=False)
    manual_reviewed: bool = False
    original_url: str = Field(default='',max_length=2000)
    resolved_url: str = Field(default='',max_length=2000)
    headline: str = Field(default="", max_length=90)
    niche: str = Field(default="", max_length=60)
    secondary_color: str = Field(default="#d8ef9a", pattern=r"^#[0-9a-fA-F]{6}$")
    logo_asset: str | None = None
    name: str = Field(min_length=2, max_length=180)
    url: str = Field(default="", max_length=2000)
    price_cents: int = Field(ge=1, le=100000000)
    message: str = Field(default="", max_length=3000)
    photo_asset: str | None = None
    brand: str = Field(default="Minha vitrine", min_length=1, max_length=45)
    color: str = Field(default="#164b3b", pattern=r"^#[0-9a-fA-F]{6}$")
    source: Literal["manual", "shopee"] = "manual"
    verification_id: str | None = None
    import_key: str | None = Field(default=None, max_length=2000)

    @model_validator(mode='after')
    def real_previous_price(self):
        if self.conditions.previous_price_cents and self.conditions.previous_price_cents<=self.price_cents:
            raise ValueError('O preço anterior conferido deve ser maior que o preço atual.')
        return self


class MessageTemplate(Command):
    name: Text
    body: str = Field(min_length=1,max_length=2000)
    archived: bool = False


class MessageTemplatePreview(Command):
    offer_id: str
    template: MessageTemplate


class ApplyOfferTemplates(Command):
    art_template_id: str | None = None
    message_template_id: str | None = None
    use_niche_defaults: bool = False


class ArtRequest(Command):
    format: Literal["square", "portrait", "story"] = "square"
    remove_background: bool = False


class Brand(Command):
    brand: str = Field(min_length=1, max_length=45)
    color: str = Field(default="#164b3b", pattern=r"^#[0-9a-fA-F]{6}$")
    secondary_color: str = Field(default="#d8ef9a", pattern=r"^#[0-9a-fA-F]{6}$")
    logo_asset: str | None = None


class ArtTemplate(Command):
    name: Text
    config: ArtConfig = Field(default_factory=ArtConfig)
    identity: Brand | None = None
    headline: str = Field(default='',max_length=90)
    archived: bool = False


class TemplatePreview(Command):
    offer_id: str
    template: ArtTemplate
    format: Literal['square','portrait','story'] = 'square'
    remove_background: bool = False


class BulkOffers(Command):
    ids: list[str] = Field(min_length=1,max_length=50)
    action: Literal['archive','restore','duplicate']


class AISettings(Command):
    enabled: bool = False
    scout_classification: bool = False
    provider: Literal['openai','gemini'] = 'openai'
    model: str = Field(default='gpt-4.1-mini',max_length=80)
    daily_requests: int = Field(default=30,ge=1,le=10000)
    daily_tokens: int = Field(default=30000,ge=1024,le=100000)
    max_output_tokens: int = Field(default=384,ge=128,le=1024)
    timeout_seconds: int = Field(default=12,ge=3,le=20)


class AIRequest(Command):
    product: Draft
    tone: Literal['direto','acolhedor','entusiasmado'] = 'direto'


class ReviewOffer(Command):
    accept: bool


class CleanupFiles(Command):
    ids: list[str] = Field(min_length=1,max_length=20)


ScoutOrder = Literal['relevance','commission','popularity','sales','rate','discount','price','rating']


class ScoutProfile(Command):
    name: Text
    niche: str = Field(default='',max_length=60)
    keywords: list[Text] = Field(default_factory=list,max_length=10)
    minimum_cents: int = Field(default=0,ge=0,le=100000000)
    maximum_cents: int = Field(default=100000000,ge=1,le=100000000)
    minimum_commission_cents: int = Field(default=0,ge=0,le=100000000)
    minimum_rate_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)
    minimum_rating: float = Field(default=0,ge=0,le=5,allow_inf_nan=False)
    minimum_sales: int = Field(default=0,ge=0,le=1000000000)
    minimum_discount_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)
    order: ScoutOrder = 'relevance'
    automatic: bool = False
    interval_minutes: int = Field(default=60,ge=15,le=10080)
    daily_requests: int = Field(default=20,ge=1,le=1000)
    destination_id: str | None = None


class ScoutSearch(Command):
    profile_id: str
    page: int = Field(default=1,ge=1,le=1000)
    keyword_index: int = Field(default=0,ge=0)


class ScoutDiscovery(Command):
    order: ScoutOrder = 'relevance'
    minimum_rate_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)
    minimum_discount_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)
    niche: str = Field(default='',max_length=60)
    keyword: str = Field(default='',max_length=120)
    page: int = Field(default=1,ge=1,le=1000)
    keyword_index: int = Field(default=0,ge=0)
    minimum_cents: int = Field(default=0,ge=0,le=100000000)
    maximum_cents: int = Field(default=100000000,ge=1,le=100000000)
    minimum_commission_cents: int = Field(default=0,ge=0,le=100000000)


class ScoutApprove(Command):
    ids: list[str] = Field(min_length=1,max_length=20)


class Enabled(Command):
    enabled: bool


class Niche(Command):
    name: Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=60)]
    keywords: list[Text] = Field(default_factory=list,max_length=20)
    active: bool = True
    art_template_id: str | None = None
    message_template_id: str | None = None


class TimeWindow(Command):
    weekdays: list[int] = Field(min_length=1,max_length=7)
    start: str = Field(pattern=r'^([01][0-9]|2[0-3]):[0-5][0-9]$')
    end: str = Field(pattern=r'^([01][0-9]|2[0-3]):[0-5][0-9]$')


class Destination(Command):
    repeat_min_delta_cents: int | None = Field(default=None,ge=1,le=100000000)
    repeat_min_delta_percent: float | None = Field(default=None,gt=0,le=100,allow_inf_nan=False)
    name: Text
    address: str = Field(default='',max_length=160)
    channel: Literal['manual','simulation','whatsapp_private','whatsapp_group'] = 'manual'
    status: Literal['active','paused','archived'] = 'paused'
    niche_ids: list[str] = Field(default_factory=list,max_length=20)
    timezone: str = Field(default='America/Sao_Paulo',max_length=80)
    windows: list[TimeWindow] = Field(default_factory=list,max_length=14)
    interval_minutes: int = Field(default=30,ge=1,le=10080)
    daily_limit: int = Field(default=10,ge=1,le=10000)
    minimum_cents: int = Field(default=0,ge=0,le=100000000)
    maximum_cents: int = Field(default=100000000,ge=1,le=100000000)
    minimum_commission_cents: int = Field(default=0,ge=0,le=100000000)
    minimum_rate_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)
    minimum_rating: float = Field(default=0,ge=0,le=5,allow_inf_nan=False)
    minimum_sales: int = Field(default=0,ge=0,le=1000000000)
    minimum_discount_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)
    required_words: list[Text] = Field(default_factory=list,max_length=20)
    excluded_words: list[Text] = Field(default_factory=list,max_length=20)
    source: Literal['any','manual','shopee'] = 'any'
    require_verified_metrics: bool = True
    sub_id: str = Field(default='',max_length=50,pattern=r'^[a-zA-Z0-9_-]*$')
    message_template: str = Field(default='{nome}\n\n{preco}\n\nConfira as condições no anúncio.\n{link}',max_length=2000)
    art_template: Literal['vitrine_moderna','oferta_relampago','premium_minimalista','eletronicos','moda_beleza'] = 'vitrine_moderna'
    art_template_id: str | None = None
    message_template_id: str | None = None
    brand: Brand | None = None
    scout_profile_id: str | None = None


class CompatibilityRequest(Command):
    offer_id: str


class DistributionRequest(Command):
    offer_id: str
    destination_id: str
    stage_only: bool = False
    send_photo: bool = False
    scheduled_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    priority: int = Field(default=0,ge=0,le=100)
    require_review: bool = True
    art: bool = False
    format: Literal['square','portrait','story'] = 'square'


class DistributionAction(Command):
    action: Literal['cancel','approve','retry']

class QueueRemoval(Command):
    job_ids: list[str] = Field(min_length=1,max_length=500)


class QueueEdit(Command):
    expected_fence: str = Field(pattern=r'^[a-f0-9]{32}$')
    message: str | None = Field(default=None,min_length=1,max_length=3000)
    priority: int | None = Field(default=None,ge=0,le=100)
    scheduled_at: AwareDatetime | None = None


class QueueRelease(Command):
    workflow: Literal['manual'] | None = None
    destination_id: str | None = Field(default=None,pattern=r'^[a-f0-9]{32}$')
    count: int | None = Field(default=1,ge=1,le=500)
    request_key: str = Field(pattern=r'^[a-f0-9]{32}$')


class ChannelConnection(Command):
    expected_revision: str | None = Field(default=None,pattern=r'^[a-f0-9]{32}$')
    name: Text
    provider: Literal['simulation','whatsapp_cloud','whatsapp_web'] = 'simulation'
    test_credentials: bool = False
    access_token: str = Field(default='',max_length=2048)
    app_secret: str = Field(default='',max_length=512)
    phone_number_id: str = Field(default='',max_length=40,pattern=r'^[0-9]*$')


class WhitelistContact(Command):
    name: Text
    phone: str = Field(min_length=8,max_length=32)
    arts: bool = True
    messages: bool = True


class PrivateBotSettings(Command):
    enabled: bool = True
    greeting: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ''
    art_template_id: str | None = None
    message_template_id: str | None = None
    format: Literal['square','portrait','story'] = 'story'
    expected_revision: int = Field(default=0, ge=0)


class SimulatedInbound(Command):
    sender: str = Field(min_length=8,max_length=32)
    text: str = Field(min_length=1,max_length=2000)
    event_id: str = Field(min_length=1,max_length=100,pattern=r'^[a-zA-Z0-9_-]+$')


class Automation(Command):
    name: Text
    enabled: bool = False
    consent: bool = False
    source: Literal['library','scout'] = 'library'
    scout_profile_id: str | None = None
    destination_ids: list[str] = Field(min_length=1,max_length=20)
    niches: list[Text] = Field(default_factory=list,max_length=20)
    interval_minutes: int = Field(default=60,ge=15,le=10080)
    max_per_run: int = Field(default=3,ge=1,le=10)
    daily_tasks: int = Field(default=20,ge=1,le=1000)
    require_review: bool = True
    art: bool = False
    format: Literal['square','portrait','story'] = 'square'
    priority: int = Field(default=0,ge=0,le=100)
    minimum_cents: int = Field(default=0,ge=0,le=100000000)
    maximum_cents: int = Field(default=100000000,ge=1,le=100000000)
    minimum_commission_cents: int = Field(default=0,ge=0,le=100000000)
    minimum_rate_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)
    minimum_rating: float = Field(default=0,ge=0,le=5,allow_inf_nan=False)
    minimum_sales: int = Field(default=0,ge=0,le=1000000000)
    minimum_discount_percent: float = Field(default=0,ge=0,le=100,allow_inf_nan=False)


class CalendarReminder(Command):
    offer_id: str
    destination_id: str
    scheduled_at: AwareDatetime
    note: str = Field(default='',max_length=500)


class CalendarReschedule(Command):
    scheduled_at: AwareDatetime


class ReminderAction(Command):
    action: Literal['cancel','complete']
