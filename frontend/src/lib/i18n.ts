import type { Category, Source, ToolName } from "@/lib/extension";

export type Lang = "ar" | "en";

export type Dictionary = {
  meta: {
    description: string;
  };
  skipToContent: string;
  brand: string;
  nav: {
    label: string;
    chat: string;
    login: string;
    register: string;
    openMenu: string;
    closeMenu: string;
  };
  language: {
    label: string;
    short: string;
  };
  hero: {
    eyebrow: string;
    title: string;
    subtitle: string;
    primary: string;
    secondary: string;
    mock: {
      label: string;
      question: string;
      answer: string;
      citation: string;
    };
  };
  features: {
    title: string;
    subtitle: string;
    items: {
      cited: { title: string; body: string };
      bilingual: { title: string; body: string };
      honest: { title: string; body: string };
      ccis: { title: string; body: string };
    };
  };
  how: {
    title: string;
    subtitle: string;
    steps: {
      ask: { title: string; body: string };
      search: { title: string; body: string };
      answer: { title: string; body: string };
    };
  };
  note: string;
  auth: {
    greeting: string;
    logout: string;
    pending: string;
    fields: {
      name: string;
      email: string;
      emailHint: string;
      password: string;
      confirm: string;
      agree: string;
      showPassword: string;
      hidePassword: string;
    };
    errors: {
      nameRequired: string;
      nameLength: string;
      emailRequired: string;
      emailDomain: string;
      passwordRequired: string;
      passwordLength: string;
      passwordWeak: string;
      confirmRequired: string;
      confirmMismatch: string;
      agreeRequired: string;
    };
    server: {
      emailTaken: string;
      invalidCredentials: string;
      serverUnavailable: string;
      validation: string;
    };
    login: {
      metaTitle: string;
      title: string;
      subtitle: string;
      submit: string;
      switchText: string;
      switchLink: string;
    };
    register: {
      metaTitle: string;
      title: string;
      subtitle: string;
      submit: string;
      switchText: string;
      switchLink: string;
    };
  };
  chat: {
    metaTitle: string;
    title: string;
    newChat: string;
    you: string;
    assistant: string;
    placeholder: string;
    send: string;
    stop: string;
    retry: string;
    copy: string;
    copied: string;
    sources: string;
    articleLabel: string;
    opensInNewTab: string;
    noSource: string;
    notFromRegulation: string;
    fromStudyPlan: string;
    fromCalendar: string;
    generalReply: string;
    searching: string;
    disclaimer: string;
    newMessages: string;
    personalNote: string;
    categories: Record<Category, string>;
    toolSources: Record<Source, string>;
    errors: {
      unavailable: string;
      invalid: string;
      extensionMissingFor: string;
      consentMissing: string;
      consentMissingFor: string;
      notSignedInFor: string;
      readFailedFor: string;
    };
    empty: {
      greeting: string;
      note: string;
      suggestions: [string, string, string, string];
    };
    extension: {
      install: string;
      installNote: string;
      download: string;
      stepsTitle: string;
      steps: [string, string, string, string];
      copy: string;
      copied: string;
      recheck: string;
      connected: string;
      allowed: string;
      separator: string;
      noneAllowed: string;
    };
    consent: {
      title: string;
      intro: string;
      tools: Record<ToolName, string>;
      fields: string;
      items: string;
      showJson: string;
      hideJson: string;
      approve: string;
      cancel: string;
      notSent: string;
    };
  };
  footer: {
    project: string;
    disclaimer: string;
    copyright: string;
  };
};

const ar: Dictionary = {
  meta: {
    description:
      "مساعد ذكي لطلاب كلية علوم الحاسب والمعلومات في جامعة الملك سعود، يجيب عن الأنظمة والخطط الدراسية والتقويم الأكاديمي مع ذكر المصدر الرسمي.",
  },
  skipToContent: "تخطي إلى المحتوى",
  brand: "KSU Agent",
  nav: {
    label: "التنقل الرئيسي",
    chat: "المحادثة",
    login: "تسجيل الدخول",
    register: "إنشاء حساب",
    openMenu: "فتح القائمة",
    closeMenu: "إغلاق القائمة",
  },
  language: {
    label: "التبديل إلى الإنجليزية",
    short: "EN",
  },
  hero: {
    eyebrow: "مساعد أكاديمي لطلاب كلية علوم الحاسب والمعلومات",
    title: "اسأل عن أنظمة الجامعة واحصل على إجابة موثّقة",
    subtitle:
      "مساعد ذكي لطلاب كلية علوم الحاسب والمعلومات، يجيب بالعربية أو الإنجليزية ويذكر المادة والرابط الرسمي مع كل إجابة.",
    primary: "ابدأ المحادثة",
    secondary: "إنشاء حساب",
    mock: {
      label: "مثال توضيحي",
      question: "متى يُحرم الطالب من دخول الاختبار النهائي؟",
      answer:
        "يوضح المساعد الشرط كما ورد في اللائحة، مع ذكر رقم المادة ورابط المستند الرسمي للتحقق منه.",
      citation: "لائحة الدراسة والاختبارات · الإصدار 2",
    },
  },
  features: {
    title: "لماذا KSU Agent؟",
    subtitle: "كل إجابة مبنية على مستند رسمي، لا على تخمين.",
    items: {
      cited: {
        title: "إجابات موثّقة",
        body: "كل إجابة تعرض نص المادة ورابط المستند الرسمي الذي استُند إليه.",
      },
      bilingual: {
        title: "عربي وإنجليزي",
        body: "اكتب سؤالك بالعربية أو الإنجليزية، ويجيبك المساعد باللغة نفسها.",
      },
      honest: {
        title: "صريح عند عدم التأكد",
        body: "إذا لم يجد مصدرًا واضحًا يقول ذلك، ويرشدك إلى المكتب المختص بدلًا من التخمين.",
      },
      ccis: {
        title: "مخصص لطلاب الكلية",
        body: "يغطي لوائح كلية علوم الحاسب والمعلومات والخطط الدراسية والتقويم الأكاديمي لطلبة البكالوريوس.",
      },
    },
  },
  how: {
    title: "كيف يعمل؟",
    subtitle: "من سؤالك إلى إجابة يمكنك التحقق منها.",
    steps: {
      ask: {
        title: "اكتب سؤالك",
        body: "اسأل عن أي شيء يخص اللوائح أو الخطة الدراسية أو التقويم الأكاديمي.",
      },
      search: {
        title: "نبحث في المصادر الرسمية",
        body: "يبحث المساعد داخل المستندات الرسمية للجامعة للعثور على المادة المتعلقة بسؤالك.",
      },
      answer: {
        title: "تحصل على إجابة مع المصدر",
        body: "تأتيك الإجابة مع اسم المستند ورقم المادة ورابطها الرسمي للتحقق.",
      },
    },
  },
  note: "الإجابات مبنية على المستندات الرسمية لجامعة الملك سعود. للقرارات الرسمية، تأكد دائمًا من عمادة القبول والتسجيل.",
  auth: {
    greeting: "مرحبًا،",
    logout: "تسجيل الخروج",
    pending: "جارٍ…",
    fields: {
      name: "الاسم الكامل",
      email: "البريد الجامعي",
      emailHint: "استخدم بريدك الجامعي",
      password: "كلمة المرور",
      confirm: "تأكيد كلمة المرور",
      agree: "أوافق على استخدام بياناتي لتشغيل الخدمة فقط",
      showPassword: "إظهار كلمة المرور",
      hidePassword: "إخفاء كلمة المرور",
    },
    errors: {
      nameRequired: "أدخل اسمك الكامل",
      nameLength: "يجب أن يكون الاسم بين حرفين و60 حرفًا",
      emailRequired: "أدخل بريدك الجامعي",
      emailDomain: "يجب أن ينتهي البريد بـ @student.ksu.edu.sa",
      passwordRequired: "أدخل كلمة المرور",
      passwordLength: "كلمة المرور يجب ألا تقل عن 8 أحرف",
      passwordWeak: "أضف حرفًا ورقمًا على الأقل إلى كلمة المرور",
      confirmRequired: "أعد إدخال كلمة المرور",
      confirmMismatch: "كلمتا المرور غير متطابقتين",
      agreeRequired: "يجب الموافقة على استخدام البيانات",
    },
    server: {
      emailTaken: "هذا البريد مسجل مسبقًا",
      invalidCredentials: "البريد أو كلمة المرور غير صحيحة",
      serverUnavailable: "تعذر الاتصال بالخادم، حاول لاحقًا",
      validation: "تحقق من الحقول أدناه",
    },
    login: {
      metaTitle: "تسجيل الدخول · KSU Agent",
      title: "تسجيل الدخول",
      subtitle: "أدخل بريدك الجامعي وكلمة المرور للمتابعة.",
      submit: "تسجيل الدخول",
      switchText: "ليس لديك حساب؟",
      switchLink: "إنشاء حساب",
    },
    register: {
      metaTitle: "إنشاء حساب · KSU Agent",
      title: "إنشاء حساب",
      subtitle: "أنشئ حسابك لتبدأ استخدام المساعد.",
      submit: "إنشاء حساب",
      switchText: "لديك حساب؟",
      switchLink: "تسجيل الدخول",
    },
  },
  chat: {
    metaTitle: "المحادثة · KSU Agent",
    title: "المحادثة",
    newChat: "محادثة جديدة",
    you: "أنت",
    assistant: "المساعد",
    placeholder: "اكتب سؤالك…",
    send: "إرسال",
    stop: "إيقاف",
    retry: "إعادة المحاولة",
    copy: "نسخ الإجابة",
    copied: "تم النسخ",
    sources: "المصادر",
    articleLabel: "المادة",
    opensInNewTab: "يفتح في تبويب جديد",
    noSource:
      "لم يُعثر على مصدر رسمي لهذه الإجابة. للتأكد، راجع عمادة القبول والتسجيل.",
    notFromRegulation:
      "هذه الإجابة مبنية على بياناتك أنت، ولا يجيب عليها حكم في اللائحة.",
    fromStudyPlan:
      "هذه الإجابة من الخطة الدراسية للبرنامج، ومصدرها جدول الخطة الدراسي المعتمد لا لائحة الدراسة والاختبارات.",
    fromCalendar:
      "هذه الإجابة من التقويم الجامعي، ومصدرها صفحة التقويم المنشورة من عمادة القبول والتسجيل لا لائحة الدراسة والاختبارات.",
    generalReply:
      "هذه إجابة عامة وليست إجابة موثّقة بمصدر، فلا يوجد نص مادة وراءها.",
    searching: "جارٍ البحث في المصادر…",
    disclaimer: "قد يخطئ المساعد. تحقق دائمًا من المصدر.",
    newMessages: "رسائل جديدة",
    personalNote: "من حسابك في Edugate — لم يُرسل إلى خادم KSU Agent",
    categories: {
      grades: "الدرجات",
      schedule: "الجدول الدراسي",
      attendance: "الغياب والتأخير",
      plan: "الخطة الدراسية",
      lms: "مقررات LMS",
    },
    toolSources: {
      edugate: "Edugate",
      lms: "البلاك بورد",
    },
    errors: {
      unavailable: "تعذر الاتصال بالخادم، حاول مرة أخرى.",
      invalid: "تعذر معالجة هذه الرسالة. جرّب صياغتها بشكل مختلف.",
      extensionMissingFor: "ثبّت إضافة KSU Agent لتقرأ بياناتك من {source}.",
      consentMissing: "افتح الإضافة واسمح بقراءة البيانات التي تحتاجها.",
      consentMissingFor: "افتح إضافة KSU Agent واسمح بقراءة «{category}».",
      notSignedInFor: "افتح {source} أو أعد تحميل صفحته في هذا المتصفح ثم سجّل الدخول.",
      readFailedFor: "تعذر قراءة بياناتك من {source}، حاول مرة أخرى.",
    },
    empty: {
      greeting: "مرحبًا {name}، كيف أقدر أساعدك؟",
      note: "الإجابات مبنية على لائحة الدراسة والاختبارات الرسمية لجامعة الملك سعود.",
      suggestions: [
        "متى يُحرم الطالب من دخول الاختبار النهائي؟",
        "ما هو الإنذار الأكاديمي ومتى يُفصل الطالب؟",
        "كيف أعتذر عن مقرر أو عن فصل دراسي؟",
        "كيف يُحسب المعدل التراكمي؟",
      ],
    },
    extension: {
      install: "اربط حسابك في Edugate وLMS — ثبّت إضافة KSU Agent",
      installNote:
        "لا نطلب كلمة مرور الجامعة أبدًا؛ تُقرأ الصفحات في متصفحك وبعد موافقتك فقط.",
      download: "نزّل الإضافة",
      stepsTitle: "خطوات التثبيت",
      steps: [
        "فك ضغط الملف واحفظ مجلد ksu-agent-extension في مكان ثابت.",
        "افتح صفحة الإضافات في Chrome وفعّل «Developer mode».",
        "اضغط «Load unpacked» واختر مجلد ksu-agent-extension.",
        "افتح Edugate وLMS وسجّل الدخول، ثم حدّث الصفحتين.",
      ],
      copy: "نسخ",
      copied: "تم النسخ",
      recheck: "ثبّتها؟ أعد الفحص",
      connected: "الإضافة متصلة (الإصدار {version})",
      allowed: "يمكن للإضافة قراءة:",
      separator: "، ",
      noneAllowed: "لم تسمح بقراءة أي بيانات بعد",
    },
    consent: {
      title: "هل أرسل هذه البيانات لهذا السؤال؟",
      intro:
        "هذا السؤال يحتاج مقارنة قيمك، وهي تُقرأ في متصفحك. إن وافقت، تُرسل مرة واحدة لخادم KSU Agent لهذا السؤال فقط، ولا تُحفظ ولا تُسجَّل.",
      tools: {
        get_gpa: "معدلك التراكمي والساعات المكتسبة من Edugate",
        get_grades: "درجات المواد لهذا الفصل من Edugate",
        get_schedule: "جدولك الدراسي من Edugate",
        get_final_exams: "مواعيد اختباراتك النهائية من Edugate",
        get_absences: "نسب الغياب لكل مقرر من Edugate",
        get_plan_progress: "الساعات المكتملة والمقررات المتبقية من Edugate",
        get_courses: "قائمة مقرراتك من البلاك بورد",
        get_assignments: "واجباتك القادمة ومواعيد تسليمها من البلاك بورد",
        get_lms_grades: "درجاتك في البلاك بورد",
      },
      fields: "الحقول: {fields}",
      items: "عدد العناصر: {count}",
      showJson: "اعرض البيانات التي ستُرسل",
      hideJson: "أخفِ البيانات",
      approve: "أوافق، أرسل لهذا السؤال",
      cancel: "لا ترسل",
      notSent: "لم يُرسل شيء إلى الخادم.",
    },
  },
  footer: {
    project: "KSU Agent · جامعة الملك سعود",
    disclaimer: "مشروع طلابي، وليس خدمة رسمية من جامعة الملك سعود.",
    copyright: "© 2026",
  },
};

const en: Dictionary = {
  meta: {
    description:
      "An AI assistant for CCIS students at King Saud University that answers questions about regulations, study plans and the academic calendar, citing the official source every time.",
  },
  skipToContent: "Skip to content",
  brand: "KSU Agent",
  nav: {
    label: "Main navigation",
    chat: "Chat",
    login: "Log in",
    register: "Create account",
    openMenu: "Open menu",
    closeMenu: "Close menu",
  },
  language: {
    label: "Switch to Arabic",
    short: "عربي",
  },
  hero: {
    eyebrow: "An academic assistant for CCIS students",
    title: "Ask about KSU regulations. Get answers you can trust.",
    subtitle:
      "An AI assistant for CCIS students that answers in Arabic or English and cites the official article and link with every answer.",
    primary: "Start chatting",
    secondary: "Create account",
    mock: {
      label: "Example",
      question: "When is a student barred from the final exam?",
      answer:
        "The assistant explains the rule exactly as the regulation states it, with the article number and a link to the official document.",
      citation: "Study and Examination Regulations · v2",
    },
  },
  features: {
    title: "Why KSU Agent?",
    subtitle: "Every answer is grounded in an official document, not a guess.",
    items: {
      cited: {
        title: "Cited answers",
        body: "Every answer shows the article and a link to the official document it came from.",
      },
      bilingual: {
        title: "Arabic & English",
        body: "Ask in either language and get the answer in the language you used.",
      },
      honest: {
        title: "Honest when unsure",
        body: "When no clear source is found, it says so and points you to the right office instead of guessing.",
      },
      ccis: {
        title: "Built for CCIS",
        body: "Covers CCIS regulations, study plans and the academic calendar for undergraduate students.",
      },
    },
  },
  how: {
    title: "How it works",
    subtitle: "From your question to an answer you can check.",
    steps: {
      ask: {
        title: "Ask your question",
        body: "Ask anything about regulations, your study plan or the academic calendar.",
      },
      search: {
        title: "We search the official KSU documents",
        body: "The assistant looks through official university documents for the article that answers your question.",
      },
      answer: {
        title: "Get an answer with its source",
        body: "The answer arrives with the document name, article number and official link so you can verify it.",
      },
    },
  },
 
  note: "Answers are based on official King Saud University documents. For official decisions, always confirm with the Deanship of Admission and Registration.",
  auth: {
    greeting: "Hi,",
    logout: "Log out",
    pending: "Please wait…",
    fields: {
      name: "Full name",
      email: "University email",
      emailHint: "Use your university email",
      password: "Password",
      confirm: "Confirm password",
      agree: "I agree that my data is used only to run the service",
      showPassword: "Show password",
      hidePassword: "Hide password",
    },
    errors: {
      nameRequired: "Enter your full name",
      nameLength: "Name must be between 2 and 60 characters",
      emailRequired: "Enter your university email",
      emailDomain: "Email must end with @student.ksu.edu.sa",
      passwordRequired: "Enter your password",
      passwordLength: "Password must be at least 8 characters",
      passwordWeak: "Add at least one letter and one number",
      confirmRequired: "Re-enter your password",
      confirmMismatch: "Passwords do not match",
      agreeRequired: "You must agree to the data use",
    },
    server: {
      emailTaken: "This email is already registered",
      invalidCredentials: "Email or password is incorrect",
      serverUnavailable: "Could not reach the server, try again later",
      validation: "Check the fields below",
    },
    login: {
      metaTitle: "Log in · KSU Agent",
      title: "Log in",
      subtitle: "Enter your university email and password to continue.",
      submit: "Log in",
      switchText: "Don't have an account?",
      switchLink: "Create account",
    },
    register: {
      metaTitle: "Create account · KSU Agent",
      title: "Create account",
      subtitle: "Create your account to start using the assistant.",
      submit: "Create account",
      switchText: "Already have an account?",
      switchLink: "Log in",
    },
  },
  chat: {
    metaTitle: "Chat · KSU Agent",
    title: "Chat",
    newChat: "New chat",
    you: "You",
    assistant: "Assistant",
    placeholder: "Type your question…",
    send: "Send",
    stop: "Stop",
    retry: "Retry",
    copy: "Copy answer",
    copied: "Copied",
    sources: "Sources",
    articleLabel: "Article",
    opensInNewTab: "opens in a new tab",
    noSource:
      "No official source was found for this answer. Please confirm with the Deanship of Admission and Registration.",
    notFromRegulation:
      "This answer rests on your own data; no rule in the regulation answers it.",
    fromStudyPlan:
      "This answer comes from the programme's study plan; its source is the plan table, not the Study and Examination Regulations.",
    fromCalendar:
      "This answer comes from the academic calendar; its source is the page published by the Deanship of Admission and Registration, not the Study and Examination Regulations.",
    generalReply:
      "This is a general reply, not a cited answer, so no article stands behind it.",
    searching: "Searching the official sources…",
    disclaimer: "The assistant can make mistakes. Always check the source.",
    newMessages: "New messages",
    personalNote: "From your Edugate — not sent to KSU Agent's server",
    categories: {
      grades: "grades",
      schedule: "class schedule",
      attendance: "absence and lateness",
      plan: "study plan",
      lms: "LMS courses",
    },
    toolSources: {
      edugate: "Edugate",
      lms: "the LMS (Blackboard)",
    },
    errors: {
      unavailable: "Could not reach the server, please try again.",
      invalid: "This message could not be processed. Try rewording it.",
      extensionMissingFor: "Install the KSU Agent extension to read your data from {source}.",
      consentMissing: "Open the extension and allow the data it needs.",
      consentMissingFor: "Open the KSU Agent extension and allow «{category}».",
      notSignedInFor: "Open or reload {source} in this browser and log in.",
      readFailedFor: "Could not read your data from {source}, please try again.",
    },
    empty: {
      greeting: "Hi {name}, how can I help?",
      note: "Answers come from the official KSU Study and Examination Regulations.",
      suggestions: [
        "When is a student barred from the final exam?",
        "What is an academic warning, and when is a student dismissed?",
        "How do I withdraw from a course or a semester?",
        "How is the cumulative GPA calculated?",
      ],
    },
    extension: {
      install: "Connect Edugate & LMS — install the KSU Agent extension",
      installNote:
        "We never ask for your KSU password. Pages are read in your browser, only after you allow it.",
      download: "Download the extension",
      stepsTitle: "How to install",
      steps: [
        "Unzip the file and keep the ksu-agent-extension folder somewhere permanent.",
        "Open Chrome's extensions page and turn on \"Developer mode\".",
        "Click \"Load unpacked\" and choose the ksu-agent-extension folder.",
        "Open Edugate and LMS, sign in, then reload both pages.",
      ],
      copy: "Copy",
      copied: "Copied",
      recheck: "Installed it? Check again",
      connected: "Extension connected (version {version})",
      allowed: "The extension can read:",
      separator: ", ",
      noneAllowed: "You haven't allowed any data yet",
    },
    consent: {
      title: "Send this data for this question?",
      intro:
        "This question needs your values compared, and they are read in your browser. If you approve, they are sent once to the KSU Agent server for this question only, and are never stored or logged.",
      tools: {
        get_gpa: "Your cumulative GPA and earned hours from Edugate",
        get_grades: "Your course grades for this term from Edugate",
        get_schedule: "Your class schedule from Edugate",
        get_final_exams: "Your final exam dates from Edugate",
        get_absences: "Your absence percentages per course from Edugate",
        get_plan_progress: "Your completed hours and remaining courses from Edugate",
        get_courses: "Your course list from the LMS",
        get_assignments: "Your upcoming assignments and their due dates from the LMS",
        get_lms_grades: "Your grades on the LMS",
      },
      fields: "Fields: {fields}",
      items: "Items: {count}",
      showJson: "Show the data that will be sent",
      hideJson: "Hide the data",
      approve: "Approve, send for this question",
      cancel: "Don't send",
      notSent: "Nothing was sent to the server.",
    },
  },
  footer: {
    project: "KSU Agent · King Saud University",
    disclaimer: "Student project — not an official KSU service.",
    copyright: "© 2026",
  },
};

export const dictionary: Record<Lang, Dictionary> = { ar, en };

