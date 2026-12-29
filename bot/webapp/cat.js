/* Кошка — талисман: белая со стрелками, а в чёрном оформлении — чёрный кот с белыми глазами, в толстом контуре и с бликами на спинке. Движение — в app.css (.cw). Используют виджет в приложении и аватарка. */
(() => {
  'use strict';
  const WHITE = { edge: '#bbc0d4', wide: 24, fur: () => '#fff', ink: '#06071d', ear: '#f2deee', lid: '#06071d', slit: '#3f8fe6', iris: ['#5596e6', '#78c6fb', '#b2ecfe'] };
  const BLACK = { edge: '#000', wide: 32, fur: (id, part) => `url(#${id}-${part})`, ear: '#0c0c0d', lid: '#c4c4ca', iris: ['#c2c2c8', '#ffffff', '#ffffff'], tom: true };
  let K = WHITE;
  // тело целое и под головой: голова качается, и за ней всегда видна шерсть, а не пейзаж
  const BODY = 'M629 1035C621 1031 615 1019 602 984C585 936 581 927 573 924C561 917 552 928 524 985C503 1025 494 1035 479 1031C458 1025 434 961 434 911L440 800C440 690 447 635 489 572C573 446 683 400 771 453C803 472 824 498 850 552C871 595 876 603 881 613C892 632 902 646 908 650C912 653 911 662 906 678C899 700 897 740 899 779C907 885 877 990 831 1012C810 1023 801 1012 795 970C793 960 791 945 789 936C777 858 753 821 729 846C718 857 708 879 691 931C660 1021 647 1042 629 1035Z';
  const TAIL = 'M919 740C895 748 870 750 846 742L848 664C865 657 885 650 902 646L908 649C924 660 942 646 950 617C956 593 953 575 935 527C906 450 908 415 941 382C969 354 1030 345 1041 368C1045 377 1043 381 1028 396C1001 424 999 442 1017 515C1036 591 1035 631 1015 670C998 704 973 723 919 740Z';
  const HEAD = 'M424 885C387 883 357 876 328 861C280 838 244 800 244 738C244 660 278 589 325 543C348 522 364 515 381 520C405 528 434 551 462 583C494 620 517 623 552 594C614 542 631 534 651 546C681 567 709 697 695 756C678 828 616 868 500 882C476 886 452 886 424 885Z';
  const EARS = 'M284 666C280 661 296 620 314 590C329 567 350 546 358 546C367 546 382 567 393 598C401 618 401 622 392 623C351 630 326 639 300 657C293 662 287 666 286 666C286 667 285 666 284 666ZM662 682C642 665 611 650 584 643C571 641 571 640 575 630C588 602 615 572 627 572C643 572 667 630 671 681C672 689 670 689 662 682Z';
  const EYE = ['M350 830C311 824 278 800 263 765C261 760 259 757 257 756C252 752 242 743 242 741C242 737 282 712 299 704C362 679 431 710 452 774C459 793 458 799 449 805C420 824 380 834 350 830Z', 'M548 832C516 827 478 811 472 800C465 786 487 742 512 723C564 682 636 687 692 735C697 740 697 741 687 751C683 755 679 760 679 761C664 808 605 840 548 832Z'];
  const IRIS = ['M274.1 745.5C289.6 717.5 352.3 706.2 381 720.2C411.7 730.7 437.6 758.6 443 791C443.4 796.2 439.1 796.7 436 799.6C414.7 813 389.2 820.1 364 819.9C322.3 820.2 277.7 789 274.1 745.5Z', 'M483.8 792C490.6 755.7 522.7 728.5 557 718.4C594.4 708.7 635.6 713.8 664.6 741C666.1 742.9 665.5 745.3 665.5 747.5C658.4 794.5 610.2 824.1 565 822.3C538 820.7 510.3 814.2 488 798.4C485.6 797.2 483.7 794.8 483.8 792Z'];
  const SLIT = ['M339.5 706C334.6 728 333 748 334.4 764C336 784 342 802 348.6 810.4C351.2 814 356.6 814 359.2 810.4C366 802 372 784 373.6 764C374.8 748 373.2 726 368.4 706Z', 'M570.6 706C565.6 727 563.8 747 565.1 763C566.8 784 573 803 580.2 811.6C583 815.2 588.2 815.2 591 811.6C598.4 803 604.4 784 605.9 763C607.2 746 605.6 725 601.6 706Z'];
  const SPOT = ['M299 756C296 748 303 737 313 730C322 723 331 721 331 727C333 737 327 747 317 753C308 758 301 759 299 756Z', 'M643 756C647 748 639 737 630 730C620 723 611 721 611 728C610 737 616 747 626 753C635 758 641 759 643 756Z'];

  // контур рисуем под заливкой: так части сливаются в одну фигуру
  const edge = (d) => `<path class="c-edge" d="${d}" fill="none" stroke="${K.edge}" stroke-width="${K.wide}" stroke-linejoin="round"/>`;
  const fill = (d, id, part) => `<path class="c-fur" d="${d}" fill="${K.fur(id, part)}"/>`;
  // Блики чёрного кота: светлый полумесяц по краю спинки, мягкий отсвет под ним, на хвосте и на макушке. У тела и хвоста
  // один переход цвета, а блики сходят на нет раньше, чем доходят до хвоста, — поэтому границы между ними не видно
  const CRESCENT = 'M494 565C573 446 683 400 771 453C803 472 824 498 850 552C826 511 800 490 768 476C690 441 588 470 494 565Z';
  const SHEEN = 'M470 640C470 620 480 585 489 572C573 446 683 400 771 453C803 472 824 498 850 552C866 585 872 600 872 612C840 668 760 700 660 700C580 700 510 680 470 640Z';
  const TAIL_LIGHT = 'M938 560C912 482 916 432 950 400C972 380 1006 374 1020 378C986 400 966 436 970 484C974 536 990 590 978 640C962 640 950 600 938 560Z';
  const CROWN = 'M352 545C378 528 412 562 446 598C480 632 526 632 562 604C604 570 630 548 646 560C660 572 670 610 676 640C664 604 650 590 632 594C606 602 584 622 556 636C522 652 478 650 444 622C414 596 386 566 364 566C340 566 318 596 302 628C312 592 330 560 352 545Z';
  const shine = (id, d, k) => (K.tom ? `<path d="${d}" fill="url(#${id}-${k})"/>` : '');
  const shines = (id) => { const line = (k, x1, y1, x2, y2, stops) => `<linearGradient id="${id}-${k}" gradientUnits="userSpaceOnUse" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}">${stops.map(([at, color, o = 1]) => `<stop offset="${at}" stop-color="${color}" stop-opacity="${o}"/>`).join('')}</linearGradient>`;
    return line('body', 0, 430, 0, 1035, [[0, '#454548'], [0.3, '#29292b'], [0.55, '#1a1a1b'], [1, '#121213']]) + line('head', 0, 520, 0, 885, [[0, '#3a3a3d'], [0.35, '#222224'], [1, '#141415']])
      + line('back', 494, 0, 850, 0, [[0, '#8b8b90', 0.5], [0.3, '#9a9a9f'], [0.62, '#8b8b90', 0.9], [1, '#6a6a6e', 0]]) + line('sheen', 480, 0, 866, 0, [[0, '#fff', 0.09], [0.6, '#fff', 0.09], [1, '#fff', 0]])
      + line('tip', 0, 376, 0, 640, [[0, '#7a7a7f', 0.75], [0.5, '#6a6a6e', 0.4], [1, '#6a6a6e', 0]]) + line('crown', 0, 540, 0, 650, [[0, '#8b8b90', 0.55], [1, '#8b8b90', 0]]); };
  const top = (id) => `${fill(HEAD, id, 'head')}${shine(id, CROWN, 'crown')}<path d="${EARS}" fill="${K.ear}"/>`;
  const tail = (inside) => `<g class="c-tail">${inside}</g>`;
  const lady = (i, id) => `<g class="c-eye"><path d="${EYE[i]}" fill="${K.ink}"/><g clip-path="url(#${id}-iris${i})"><path d="${IRIS[i]}" fill="url(#${id}-blue)"/>
      <g class="c-pupil"><path d="${SLIT[i]}" fill="none" stroke="${K.slit}" stroke-opacity="0.75" stroke-width="15"/><path d="${SLIT[i]}" fill="${K.ink}"/></g></g><path d="${IRIS[i]}" fill="none" stroke="${K.ink}" stroke-width="1.6"/><path d="${SPOT[i]}" fill="#fff"/></g>`;
  // у кота глаза без стрелок: белые, в толстой чёрной обводке, зрачок овальный с искоркой
  const PUPIL = [[356, 765], [572, 765]];
  const tom = (i, id) => { const [x, y] = PUPIL[i]; return `<g class="c-eye"><path d="${IRIS[i]}" fill="url(#${id}-blue)" stroke="#000" stroke-width="34" stroke-linejoin="round" paint-order="stroke"/><g clip-path="url(#${id}-iris${i})">
      <g class="c-pupil"><ellipse cx="${x}" cy="${y}" rx="20" ry="37" fill="#000"/><circle cx="${x + 9}" cy="${y - 17}" r="8.5" fill="#fff"/></g></g></g>`; };
  const eye = (i, id) => (K.tom ? tom : lady)(i, id);
  const lids = () => `<path d="M264 748C296 792 382 806 432 776M676 748C644 792 558 806 508 776${K.tom ? '' : 'M284 772L262 786M318 791L304 810M656 772L678 786M622 791L636 810'}" fill="none" stroke="${K.lid}" stroke-width="13" stroke-linecap="round"/>`;

  const defs = (id) => `<defs><linearGradient id="${id}-blue" gradientUnits="userSpaceOnUse" x1="0" y1="716" x2="0" y2="820"><stop offset="0" stop-color="${K.iris[0]}"/><stop offset="0.45" stop-color="${K.iris[1]}"/><stop offset="1" stop-color="${K.iris[2]}"/></linearGradient>
      <clipPath id="${id}-iris0"><path d="${IRIS[0]}"/></clipPath><clipPath id="${id}-iris1"><path d="${IRIS[1]}"/></clipPath>${K.tom ? shines(id) : ''}</defs>`;

  // глаза есть и открытые, и закрытые: какие видно, решает класс sleep / awake у карточки (app.css)
  // рамка с запасом под поднятый хвост: Safari обрезает анимацию, которая вышла за рамку
  const cat = (id = 'c') => `<svg class="cat" viewBox="0 0 900 740" aria-hidden="true">${defs(id)}<g transform="translate(-212 -312)">
    <g class="c-body">${tail(edge(TAIL))}${edge(BODY)}${tail(fill(TAIL, id, 'body') + shine(id, TAIL_LIGHT, 'tip'))}${fill(BODY, id, 'body')}${shine(id, SHEEN, 'sheen')}${shine(id, CRESCENT, 'back')}</g>
    <g class="c-head"><g class="c-nod">${edge(HEAD)}${top(id)}<g class="c-open">${eye(0, id)}${eye(1, id)}</g><g class="c-lids">${lids()}</g></g></g>
  </g></svg>`;

  // одна мордочка — на карточке со ссылкой; свои id, чтобы не спорить с большой кошкой на том же экране.
  // Нажали — оживает и подмигивает: правила .wink в app.css
  const wink = () => `<path class="f-wink" d="M486 790C524 738 618 728 668 774${K.tom ? '' : 'M668 774L696 748M644 754L664 726'}" fill="none" stroke="${K.tom ? '#fff' : K.ink}" stroke-width="26" stroke-linecap="round" stroke-linejoin="round"/>`;
  const face = () => `<svg class="cat-face" viewBox="222 492 496 416" aria-hidden="true">${defs('f')}${edge(HEAD)}${top('f')}${eye(0, 'f')}<g class="f-open">${eye(1, 'f')}</g>${wink()}</svg>`;

  // выглядывает из-за карточки: край карточки — на высоте 850, лапки лежат на нём
  const paw = (x) => `<path d="M${x - 46} 852C${x - 46} 800 ${x + 46} 800 ${x + 46} 852V876C${x + 46} 918 ${x - 46} 918 ${x - 46} 876Z" fill="${K.tom ? '#2a2a2c' : '#fff'}" stroke="${K.edge}" stroke-width="${K.wide / 2}"/>
      <path d="M${x - 15} 880V904M${x + 15} 880V904" stroke="${K.edge}" stroke-width="9" stroke-linecap="round"/>`;
  const peek = () => `<svg class="cat" viewBox="222 492 496 430" aria-hidden="true">${defs('p')}<clipPath id="p-edge"><path d="M100 380H840V850H100Z"/></clipPath>
    <g clip-path="url(#p-edge)"><g class="pk-head">${edge(HEAD)}${top('p')}${eye(0, 'p')}${eye(1, 'p')}</g></g><g class="pk-paws">${paw(318)}${paw(612)}</g></svg>`;

  // кошка нужного цвета, каким бы ни было оформление приложения, — для выбора кошки и картинки в сторис
  const of = (dark) => { const was = K; K = dark ? BLACK : WHITE; const svg = cat(dark ? 'cb' : 'cw'); K = was; return svg; };
  window.ZCat = { cat, face, peek, of, mono: (on) => { K = on ? BLACK : WHITE; } };
})();
