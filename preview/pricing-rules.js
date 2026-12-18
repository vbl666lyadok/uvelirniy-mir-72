/* Presentation discounts. Highest priority wins; discounts are never added together.
   Conditions use the same category, metal and stone values as catalogue filters. */
window.UM_PRICING_RULES = [
  {id:'rings',priority:10,percent:20,when:{c:'Кольца'}},
  {id:'earrings',priority:10,percent:15,when:{c:'Серьги'}},
  {id:'wedding',priority:10,percent:10,when:{c:'Обручальные'}},
  {id:'necklaces',priority:10,percent:20,when:{c:'Колье'}},
  {id:'bracelets',priority:10,percent:15,when:{c:'Браслеты'}},
  {id:'chains',priority:10,percent:10,when:{c:'Цепи'}},
  {id:'pendants',priority:10,percent:20,when:{c:'Подвесы'}},
  {id:'silver',priority:20,percent:25,when:{m:'Серебро'}},
  {id:'white-gold-lab-rings',priority:30,percent:30,when:{c:'Кольца',m:'Белое золото',s:'Выращенные бриллианты'}},
  {id:'lab-earrings',priority:30,percent:25,when:{c:'Серьги',s:'Выращенные бриллианты'}}
];
